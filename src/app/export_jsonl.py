"""
Export annotated rows to JSONL:
python -m app.export_jsonl --out annotated.jsonl
"""
import argparse
import asyncio
import json
from sqlalchemy import select
from .db import AsyncSessionLocal, init_db
from .models import RawEvent, Annotation

async def export_annotations(out_path: str):
    await init_db()
    async with AsyncSessionLocal() as session:
        # join annotations and raw events
        q = select(Annotation, RawEvent).join(RawEvent, Annotation.raw_event_id == RawEvent.id)
        res = await session.execute(q)
        rows = res.all()
        with open(out_path, "w", encoding="utf-8") as fh:
            for ann, raw in rows:
                try:
                    raw_obj = json.loads(raw.raw)
                except Exception:
                    raw_obj = {"raw": raw.raw}
                payload = {
                    "annotation_id": ann.id,
                    "raw_event_id": raw.id,
                    "symbol": raw.symbol,
                    "event_type": raw.event_type,
                    "label": ann.label,
                    "note": ann.note,
                    "ingest_ts": raw.ingest_ts.isoformat(),
                    "raw": raw_obj,
                }
                fh.write(json.dumps(payload) + "\n")
    print("Exported", out_path)

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=str, default="annotated.jsonl")
    args = parser.parse_args()
    asyncio.run(export_annotations(args.out))
