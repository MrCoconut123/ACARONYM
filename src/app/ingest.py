"""
Async-friendly starter for Alpaca-py streams (compatible with alpaca-py >=0.4x).
Run: python -m app.ingest
"""
import asyncio
import json
import logging
from datetime import datetime
import os
import sys

from alpaca.data.live import StockDataStream

from .config import ALPACA_API_KEY, ALPACA_SECRET_KEY, SUBSCRIBE_SYMBOLS, LOG_LEVEL
from .db import init_db, AsyncSessionLocal
from .models import RawEvent

logging.basicConfig(level=getattr(logging, LOG_LEVEL.upper(), logging.INFO))
logger = logging.getLogger("ingest")

async def save_raw_event(session, symbol: str, event_type: str, raw_obj: dict):
    raw_json = json.dumps(raw_obj)
    r = RawEvent(symbol=symbol, event_type=event_type, raw=raw_json, ingest_ts=datetime.utcnow())
    session.add(r)
    await session.commit()
    await session.refresh(r)
    return r

async def on_trade(trade):
    """
    Coroutine handler for trade messages from Alpaca.
    Alpaca may pass either a pydantic model or a dict.
    """
    try:
        trade_dict = trade.dict() if hasattr(trade, "dict") else trade.__dict__ if hasattr(trade, "__dict__") else dict(trade)
    except Exception:
        trade_dict = {"raw": str(trade)}
    symbol = trade_dict.get("symbol") or trade_dict.get("S") or "UNKNOWN"

    async with AsyncSessionLocal() as session:
        r = await save_raw_event(session, symbol, "trade", trade_dict)
        logger.info("Saved trade id=%s symbol=%s", r.id, symbol)

def ensure_env_vars():
    if not ALPACA_API_KEY or not ALPACA_SECRET_KEY:
        logger.error("ALPACA_API_KEY and ALPACA_SECRET_KEY must be set in environment.")
        return False
    return True

def main():
    # Ensure DB schema exists (run init_db coroutine synchronously)
    asyncio.run(init_db())

    if not ensure_env_vars():
        return

    # Create stream (note: run() will start the internal event loop)
    stream = StockDataStream(api_key=ALPACA_API_KEY, secret_key=ALPACA_SECRET_KEY, raw_data=False)

    # Subscribe to trades by passing the handler and symbol list
    # If you want all symbols use "*" as a symbol
    symbols = [s.strip().upper() for s in SUBSCRIBE_SYMBOLS if s.strip()]
    if not symbols:
        symbols = ["AAPL"]

    # subscribe_trades expects: handler (coroutine) then symbols
    stream.subscribe_trades(on_trade, *symbols)
    logger.info("Subscribed trades for %s", symbols)

    logger.info("Starting Alpaca data stream (this will block until stopped). Press Ctrl+C to exit.")
    try:
        # This starts the stream's internal event loop and blocks until stop() is called.
        stream.run()
    except KeyboardInterrupt:
        logger.info("Keyboard interrupt received — stopping stream")
        stream.stop()
    except Exception as exc:
        logger.exception("Stream error: %s", exc)
    finally:
        try:
            stream.stop()
        except Exception:
            pass
        logger.info("Stream stopped")

if __name__ == "__main__":
    # Ensure src is on path when run directly (helps avoid import issues)
    here = os.path.dirname(os.path.abspath(__file__))
    project_root = os.path.dirname(here)
    if project_root not in sys.path:
        sys.path.insert(0, project_root)
    main()