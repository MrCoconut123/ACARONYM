"""Simple auto-trader: pick top 3 1-day gainers and place paper market orders.

Usage: run from repository root with working dir set to project root.
Set `ALPACA_API_KEY` and `ALPACA_SECRET_KEY` in the environment (paper keys).
"""
import os
import sys
from typing import List

def main(universe: List[str] = None, qty: int = 10, top_n: int = 3, dry_run: bool = False):
    universe = universe or ["AAPL", "MSFT", "AMZN", "GOOG", "TSLA"]
    try:
        from alpaca.data.historical.stock import StockHistoricalDataClient
        from alpaca.data.requests import StockBarsRequest
        from alpaca.data.timeframe import TimeFrame
        from alpaca.trading.client import TradingClient
        from alpaca.trading.requests import MarketOrderRequest
        from alpaca.trading.enums import OrderSide, TimeInForce
    except Exception as e:
        print("alpaca-py not installed or unexpected version:", e)
        return 2

    key = os.environ.get("ALPACA_API_KEY")
    secret = os.environ.get("ALPACA_SECRET_KEY")
    if not key or not secret:
        print("ALPACA_API_KEY and ALPACA_SECRET_KEY must be set in environment.")
        return 3

    data_client = StockHistoricalDataClient(api_key=key, secret_key=secret)
    trader = TradingClient(key, secret, paper=True)

    movers = []
    for sym in universe:
        try:
            req = StockBarsRequest(symbol_or_symbols=[sym], timeframe=TimeFrame.Day, limit=2)
            resp = data_client.get_stock_bars(req)
            bars = []
            # resp is a BarSet mapping symbol->list
            if hasattr(resp, "__iter__"):
                # resp may be a BarSet; try to extract bars for symbol
                try:
                    bars = list(resp[sym])
                except Exception:
                    # try to iterate values
                    for v in resp:
                        bars = list(v)
                        break
            if len(bars) < 2:
                continue
            prev = bars[-2]
            last = bars[-1]
            prev_close = getattr(prev, "c", getattr(prev, "close", None))
            last_close = getattr(last, "c", getattr(last, "close", None))
            if prev_close is None or last_close is None:
                continue
            pct = (last_close - prev_close) / prev_close * 100 if prev_close else 0
            movers.append((sym, pct, float(last_close)))
        except Exception as e:
            print(f"failed to fetch bars for {sym}: {e}")

    if not movers:
        print("No market data fetched; aborting.")
        return 4

    movers.sort(key=lambda x: x[1], reverse=True)
    picks = movers[:top_n]

    print("Selected picks (symbol, %chg, price):")
    for p in picks:
        print(p)

    for sym, pct, price in picks:
        side = OrderSide.BUY
        req = MarketOrderRequest(symbol=sym, qty=qty, side=side, time_in_force=TimeInForce.DAY)
        try:
            if dry_run:
                print(f"Dry-run: would submit order for {sym} qty={qty}")
            else:
                order = trader.submit_order(order_data=req)
                print("Order submitted:", order)
        except Exception as exc:
            print(f"Order submission failed for {sym}:", exc)

    return 0


if __name__ == "__main__":
    # simple cli parsing
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--universe", nargs="*", help="Symbols to consider")
    parser.add_argument("--qty", type=int, default=10)
    parser.add_argument("--top", type=int, default=3)
    parser.add_argument("--dry-run", action="store_true", dest="dry_run", help="Do not submit orders; only print picks")
    args = parser.parse_args()
    sys.exit(main(universe=args.universe if args.universe else None, qty=args.qty, top_n=args.top, dry_run=args.dry_run))
