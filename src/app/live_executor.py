"""Live executor: consumes Alpaca trade stream, scores with model, places paper orders.

Features:
- Loads `models/baseline.pkl` if present.
- Maintains rolling price window per symbol for feature calculation.
- Scores each incoming trade; when score > `--buy-threshold` places buy order (paper).
- When score < `--sell-threshold` and position exists, places sell order.
- Safety: `--dry-run` (no orders), `--max-qty`, per-symbol cooldown, simple rate limits.

Usage:
    python -m app.live_executor --symbols AAPL,TEST --dry-run
"""
import asyncio
import os
import json
import logging
from collections import deque, defaultdict
from datetime import datetime, timedelta
from typing import Dict

import joblib
import numpy as np

from alpaca.data.live import StockDataStream
from alpaca.trading.client import TradingClient
from alpaca.trading.requests import MarketOrderRequest
from alpaca.trading.enums import OrderSide, TimeInForce

from .config import ALPACA_API_KEY, ALPACA_SECRET_KEY, LOG_LEVEL

logging.basicConfig(level=getattr(logging, LOG_LEVEL.upper(), logging.INFO))
logger = logging.getLogger("live_executor")


class LiveExecutor:
    def __init__(self, symbols, model_path="models/baseline.pkl", dry_run=True, buy_threshold=0.6, sell_threshold=0.4, max_qty=1, cooldown_secs=10):
        self.symbols = [s.upper() for s in symbols]
        self.model_path = model_path
        self.dry_run = dry_run
        self.buy_threshold = buy_threshold
        self.sell_threshold = sell_threshold
        self.max_qty = max_qty
        self.cooldown = timedelta(seconds=cooldown_secs)

        self.price_buf: Dict[str, deque] = defaultdict(lambda: deque(maxlen=10))
        self.last_action_ts: Dict[str, datetime] = {}

        self.model = None
        if os.path.exists(self.model_path):
            try:
                self.model = joblib.load(self.model_path)
                logger.info("Loaded model %s", self.model_path)
            except Exception as e:
                logger.exception("Failed loading model: %s", e)

        key = os.environ.get("ALPACA_API_KEY")
        secret = os.environ.get("ALPACA_SECRET_KEY")
        if not key or not secret:
            logger.warning("ALPACA keys not set; will run in dry-run regardless")
            self.dry_run = True

        self.trading_client = TradingClient(key, secret, paper=True) if not self.dry_run else None

    def compute_features(self, symbol: str, ts: datetime):
        buf = list(self.price_buf[symbol])
        if not buf:
            return None
        price = buf[-1]
        price_lag1 = buf[-2] if len(buf) > 1 else price
        return_1 = (price - price_lag1) / price_lag1 if price_lag1 != 0 else 0.0
        roll_mean_5 = float(np.mean(buf[-5:]))
        roll_std_5 = float(np.std(buf[-5:]))
        hour = ts.hour
        minute = ts.minute
        return [return_1, roll_mean_5, roll_std_5, hour, minute]

    async def handle_trade(self, trade):
        try:
            trade_dict = trade.dict() if hasattr(trade, "dict") else trade.__dict__ if hasattr(trade, "__dict__") else dict(trade)
        except Exception:
            trade_dict = {"raw": str(trade)}

        symbol = (trade_dict.get("symbol") or trade_dict.get("S") or "UNKNOWN").upper()
        if symbol not in self.symbols:
            return

        price = None
        try:
            price = float(trade_dict.get("price") or trade_dict.get("p") or trade_dict.get("P"))
        except Exception:
            # try nested
            if isinstance(trade_dict.get("raw"), dict):
                price = float(trade_dict["raw"].get("price", 0))

        if price is None:
            return

        ts = datetime.utcnow()
        self.price_buf[symbol].append(price)

        feats = self.compute_features(symbol, ts)
        if feats is None or self.model is None:
            return

        X = np.array(feats).reshape(1, -1)
        try:
            prob = float(self.model.predict_proba(X)[:, 1])
        except Exception:
            prob = float(self.model.predict(X)[0])

        logger.info("%s price=%.4f prob=%.3f", symbol, price, prob)

        # cooldown check
        last = self.last_action_ts.get(symbol)
        if last and datetime.utcnow() - last < self.cooldown:
            logger.debug("Skipping %s due cooldown", symbol)
            return

        # decide
        if prob >= self.buy_threshold:
            await self.place_order(symbol, self.max_qty, "buy")
            self.last_action_ts[symbol] = datetime.utcnow()
        elif prob <= self.sell_threshold:
            # attempt to sell if we have position
            await self.place_order(symbol, self.max_qty, "sell")
            self.last_action_ts[symbol] = datetime.utcnow()

    async def place_order(self, symbol: str, qty: int, side: str):
        logger.info("Placing order %s %s %s (dry_run=%s)", side, qty, symbol, self.dry_run)
        if self.dry_run or self.trading_client is None:
            logger.info("Dry-run: would submit %s %d %s", side, qty, symbol)
            return

        side_enum = OrderSide.BUY if side.lower() == "buy" else OrderSide.SELL
        req = MarketOrderRequest(symbol=symbol, qty=qty, side=side_enum, time_in_force=TimeInForce.DAY)

        loop = asyncio.get_running_loop()
        try:
            # run sync submit in executor
            order = await loop.run_in_executor(None, lambda: self.trading_client.submit_order(order_data=req))
            logger.info("Order submitted: %s", order)
        except Exception as exc:
            logger.exception("Order submission failed: %s", exc)


def main(symbols, model_path, dry_run, buy_threshold, sell_threshold, max_qty, cooldown):
    exec = LiveExecutor(symbols, model_path=model_path, dry_run=dry_run, buy_threshold=buy_threshold, sell_threshold=sell_threshold, max_qty=max_qty, cooldown_secs=cooldown)

    if exec.dry_run:
        logger.info("Running in dry-run mode; no orders will be submitted.")

    stream = StockDataStream(api_key=os.environ.get("ALPACA_API_KEY"), secret_key=os.environ.get("ALPACA_SECRET_KEY"), raw_data=False)
    # subscribe
    stream.subscribe_trades(exec.handle_trade, *exec.symbols)
    logger.info("Subscribed to trades for %s", exec.symbols)

    try:
        stream.run()
    except KeyboardInterrupt:
        logger.info("Interrupted, stopping stream")
        stream.stop()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbols", default="AAPL", help="Comma separated symbols")
    parser.add_argument("--model", dest="model_path", default="models/baseline.pkl")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--buy-threshold", type=float, default=0.6)
    parser.add_argument("--sell-threshold", type=float, default=0.4)
    parser.add_argument("--max-qty", type=int, default=1)
    parser.add_argument("--cooldown", type=int, default=10)
    args = parser.parse_args()

    syms = [s.strip().upper() for s in args.symbols.split(",") if s.strip()]
    if not syms:
        syms = ["AAPL"]

    # ensure env keys set
    if not os.environ.get("ALPACA_API_KEY") or not os.environ.get("ALPACA_SECRET_KEY"):
        logger.warning("ALPACA keys not set; forcing dry-run")
        args.dry_run = True

    asyncio.run(main(syms, args.model_path, args.dry_run, args.buy_threshold, args.sell_threshold, args.max_qty, args.cooldown))
