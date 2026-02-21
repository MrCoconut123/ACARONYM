"""Seed the database with sample RawEvent and Annotation rows for testing.

Usage:
    python -m app.seed_sample_data
"""
import os
import json
from datetime import datetime, timedelta
import random

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from .config import DB_URL
from .models import Base, RawEvent, Annotation


def get_sync_url():
    db_url = os.environ.get("DB_URL") or str(DB_URL)
    return str(db_url).replace("+aiosqlite", "")


def main(n=50, db_path=None):
    url = get_sync_url() if db_path is None else db_path
    engine = create_engine(url, future=True)
    Base.metadata.create_all(engine)

    now = datetime.utcnow()
    symbols = ["AAPL", "TEST"]

    with Session(engine) as session:
        # insert raw events
        raws = []
        for i in range(n):
            sym = random.choice(symbols)
            price = round(100 + random.uniform(-1, 1) + i * 0.01, 2)
            raw = RawEvent(symbol=sym, event_type="trade", raw=json.dumps({"price": price}), ingest_ts=now + timedelta(seconds=i))
            session.add(raw)
            raws.append(raw)
        session.commit()

        # create annotations for some raws
        for r in raws[::3]:
            label = random.choice(["buy", "sell"])
            ann = Annotation(raw_event_id=r.id, label=label, note=None)
            session.add(ann)
        session.commit()

    print(f"Seeded {n} RawEvent rows and {len(raws[::3])} Annotations into {url}")


if __name__ == "__main__":
    main()
