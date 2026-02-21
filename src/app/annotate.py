"""
Small CLI to list raw events and attach a label.
Usage:
  python -m app.annotate --list 20
  python -m app.annotate --id 3 --label spike --note "sudden jump"
"""
import argparse
import asyncio
import json
from sqlalchemy import select
from .db import AsyncSessionLocal, init_db
from .models import RawEvent, Annotation

async def list_events(limit: int = 10):
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(RawEvent).order_by(RawEvent.ingest_ts.desc()).limit(limit))
        rows = result.scalars().all()
        for r in rows:
            print(f"id={r.id} symbol={r.symbol} type={r.event_type} ts={r.ingest_ts}")
            print("  raw:", (r.raw[:200] + "...") if len(r.raw) > 200 else r.raw)
            print("-" * 60)

async def add_annotation(raw_event_id: int, label: str, note: str = None):
    async with AsyncSessionLocal() as session:
        # ensure event exists
        e = await session.get(RawEvent, raw_event_id)
        if not e:
            print("Raw event not found:", raw_event_id)
            return
        ann = Annotation(raw_event_id=raw_event_id, label=label, note=note)
        session.add(ann)
        await session.commit()
        await session.refresh(ann)
        print("Saved annotation id=", ann.id)

async def cli_main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--list", type=int, help="List latest N raw events", default=0)
    parser.add_argument("--id", type=int, help="Raw event id to annotate")
    parser.add_argument("--label", type=str, help="Label to apply")
    parser.add_argument("--note", type=str, help="Optional note")
    args = parser.parse_args()

    await init_db()

    if args.list and args.list > 0:
        await list_events(args.list)
        return

    if args.id and args.label:
        await add_annotation(args.id, args.label, args.note)
    else:
        parser.print_help()

if __name__ == "__main__":
    asyncio.run(cli_main())
