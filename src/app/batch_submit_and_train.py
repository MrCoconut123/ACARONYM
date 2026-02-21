"""Submit multiple paper orders, save them to DB, auto-annotate, export, featurize, and retrain.

Usage:
    python -m app.batch_submit_and_train --count 5 --symbol AAPL --qty 1 --side buy
"""
import argparse
import asyncio
import json
from datetime import datetime

from alpaca.trading.client import TradingClient
from alpaca.trading.requests import MarketOrderRequest
from alpaca.trading.enums import OrderSide, TimeInForce

from .config import ALPACA_API_KEY, ALPACA_SECRET_KEY
from .db import init_db, AsyncSessionLocal
from .models import RawEvent, Annotation


def make_order_request(symbol: str, qty: int, side: str):
    side_enum = OrderSide.BUY if side.lower() == "buy" else OrderSide.SELL
    req = MarketOrderRequest(symbol=symbol, qty=qty, side=side_enum, time_in_force=TimeInForce.DAY)
    return req


async def save_order_and_annotation(order_obj, symbol: str, side: str):
    # serialize order to JSON-friendly structure
    try:
        raw_obj = order_obj._raw if hasattr(order_obj, "_raw") else (order_obj.dict() if hasattr(order_obj, "dict") else order_obj.__dict__)
    except Exception:
        raw_obj = str(order_obj)

    raw_json = json.dumps(raw_obj, default=str)

    async with AsyncSessionLocal() as session:
        r = RawEvent(symbol=symbol, event_type="order", raw=raw_json, ingest_ts=datetime.utcnow())
        session.add(r)
        await session.commit()
        await session.refresh(r)

        ann = Annotation(raw_event_id=r.id, label=side, note="auto-labeled from order")
        session.add(ann)
        await session.commit()


async def async_main(count: int, symbol: str, qty: int, side: str):
    # ensure DB
    await init_db()

    if not ALPACA_API_KEY or not ALPACA_SECRET_KEY:
        print("ALPACA_API_KEY and ALPACA_SECRET_KEY must be set in environment.")
        return 2

    client = TradingClient(ALPACA_API_KEY, ALPACA_SECRET_KEY, paper=True)

    loop = asyncio.get_running_loop()

    def submit_sync(req):
        return client.submit_order(order_data=req)

    for i in range(count):
        req = make_order_request(symbol, qty, side)
        print(f"Submitting order {i+1}/{count}: {side} {qty} {symbol}")
        try:
            order = await loop.run_in_executor(None, submit_sync, req)
            print("Order submitted:", getattr(order, "id", str(order)))
        except Exception as exc:
            print("Order submission failed:", exc)
            continue

        await save_order_and_annotation(order, symbol, side)

    # export annotated.jsonl
    from .export_jsonl import export_annotations
    out_jsonl = "annotated.jsonl"
    await export_annotations(out_jsonl)

    # run feature pipeline and training (run blocking functions in executor)
    def run_feature_and_train():
        from .feature_pipeline import main as feat_main
        from .train import main as train_main
        feat_main(in_path=out_jsonl, out_path="features.parquet")
        train_main(in_path="features.parquet", model_out="models/baseline.pkl")

    await loop.run_in_executor(None, run_feature_and_train)
    print("Done: submitted orders, exported annotations, created features, and trained model.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=5)
    parser.add_argument("--symbol", type=str, default="AAPL")
    parser.add_argument("--qty", type=int, default=1)
    parser.add_argument("--side", choices=["buy", "sell"], default="buy")
    args = parser.parse_args()
    asyncio.run(async_main(args.count, args.symbol, args.qty, args.side))


if __name__ == "__main__":
    main()
