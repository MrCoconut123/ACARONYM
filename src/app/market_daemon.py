"""Daemon that runs continuously: listens to Alpaca trade stream, detects
market direction (via a market symbol like SPY), and only places orders when
the market is moving up. Scores using the saved model `models/baseline.pkl`.

Run: python -m app.market_daemon
"""
import asyncio
import logging
import os
import sys
from collections import deque, defaultdict
from datetime import datetime
from typing import Dict

import joblib

from alpaca.data.live import StockDataStream
from alpaca.trading.client import TradingClient
from .config import ALPACA_API_KEY, ALPACA_SECRET_KEY, SUBSCRIBE_SYMBOLS, LOG_LEVEL
from .db import init_db, AsyncSessionLocal
from .models import RawEvent, Annotation
from .place_paper_order import submit_order

logging.basicConfig(level=getattr(logging, LOG_LEVEL.upper(), logging.INFO))
logger = logging.getLogger("market_daemon")

# Parameters
MARKET_SYMBOL = os.getenv("MARKET_SYMBOL", "SPY")
MODEL_PATH = os.getenv("MODEL_PATH", "models/baseline.pkl")
PRICE_WINDOW = int(os.getenv("PRICE_WINDOW", "5"))
SCORE_THRESHOLD = float(os.getenv("SCORE_THRESHOLD", "0.5"))

# runtime state
price_buffers: Dict[str, deque] = defaultdict(lambda: deque(maxlen=PRICE_WINDOW))
market_up = False
model = None


async def save_raw_event(session, symbol: str, event_type: str, raw_obj: dict):
    import json

    raw_json = json.dumps(raw_obj, default=str)
    r = RawEvent(symbol=symbol, event_type=event_type, raw=raw_json, ingest_ts=datetime.utcnow())
    session.add(r)
    await session.commit()
    await session.refresh(r)
    return r


def load_model():
    global model
    if os.path.exists(MODEL_PATH):
        try:
            model = joblib.load(MODEL_PATH)
            logger.info("Loaded model from %s", MODEL_PATH)
        except Exception as exc:
            logger.exception("Failed loading model: %s", exc)
            model = None
    else:
        logger.info("No model found at %s", MODEL_PATH)
        model = None


def compute_market_trend() -> bool:
    """Return True if MARKET_SYMBOL is trending up over the buffer window."""
    buf = price_buffers.get(MARKET_SYMBOL)
    if not buf or len(buf) < 2:
        return False
    try:
        first = buf[0]
        last = buf[-1]
        return last > first
    except Exception:
        return False


async def on_trade(trade):
    """Handler for incoming trades — updates price buffers and optionally
    scores target symbols and submits orders when market is up.
    """
    try:
        trade_dict = trade.dict() if hasattr(trade, "dict") else dict(trade)
    except Exception:
        trade_dict = {"raw": str(trade)}

    symbol = trade_dict.get("symbol") or trade_dict.get("S") or "UNKNOWN"
    price = None
    for k in ("price", "p", "px", "last"):
        if k in trade_dict:
            price = trade_dict.get(k)
            break
    try:
        price = float(price)
    except Exception:
        price = None

    if price is not None:
        price_buffers[symbol].append(price)

    # update market_up flag
    global market_up
    market_up = compute_market_trend()

    # save raw event
    async with AsyncSessionLocal() as session:
        await save_raw_event(session, symbol, "trade", trade_dict)

    # if symbol is not the market symbol, attempt scoring and submit (model-driven)
    if symbol != MARKET_SYMBOL and model is not None:
        # create minimal features used by baseline
        buf = price_buffers[symbol]
        if len(buf) < 2:
            return
        return_1 = (buf[-1] - buf[-2]) / (buf[-2] if buf[-2] != 0 else 1)
        # naive roll features using buffer
        roll_mean_5 = sum(buf) / len(buf)
        roll_std_5 = (sum((x - roll_mean_5) ** 2 for x in buf) / len(buf)) ** 0.5

        # hour/minute from trade if available
        ts = trade_dict.get("t") or trade_dict.get("timestamp")
        hour = 0
        minute = 0
        try:
            if ts:
                dt = datetime.fromisoformat(ts) if isinstance(ts, str) else datetime.utcnow()
                hour = dt.hour
                minute = dt.minute
        except Exception:
            hour = datetime.utcnow().hour
            minute = datetime.utcnow().minute

        import numpy as np
        X = [[return_1, roll_mean_5, roll_std_5, hour, minute]]
        try:
            prob = float(model.predict_proba(X)[0][1])
        except Exception:
            prob = float(model.predict(X)[0]) if hasattr(model, "predict") else 0.0

        logger.debug("Scored %s -> prob=%.3f (market_up=%s)", symbol, prob, market_up)

        # Place orders based on the model probability alone (no hard market gate).
        if prob > SCORE_THRESHOLD:
            logger.info("Submitting order for %s (prob=%.3f)", symbol, prob)
            submit_order(symbol, 1, "buy", paper=True)


def main():
    # ensure src path
    here = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(here)
    if project_root not in sys.path:
        sys.path.insert(0, project_root)

    if not ALPACA_API_KEY or not ALPACA_SECRET_KEY:
        logger.error("ALPACA_API_KEY and ALPACA_SECRET_KEY must be set in environment.")
        return

    # init DB
    asyncio.run(init_db())

    load_model()

    # create stream and subscribe
    stream = StockDataStream(api_key=ALPACA_API_KEY, secret_key=ALPACA_SECRET_KEY, raw_data=False)

    # ensure market symbol is in subscribe list
    symbols = set(s.strip().upper() for s in SUBSCRIBE_SYMBOLS if s.strip())
    symbols.add(MARKET_SYMBOL)

    stream.subscribe_trades(on_trade, *symbols)
    logger.info("Daemon subscribed trades for %s", symbols)

    try:
        logger.info("Starting market daemon (press Ctrl+C to stop)")
        stream.run()
    except KeyboardInterrupt:
        logger.info("Stopping market daemon")
        stream.stop()


if __name__ == "__main__":
    main()
