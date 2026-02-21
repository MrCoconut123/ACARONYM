"""Submit a single paper order via Alpaca using environment keys.

Usage:
    python -m app.place_paper_order --symbol AAPL --qty 1 --side buy
"""
import argparse
import os
import sys


def submit_order(symbol: str, qty: int, side: str, paper: bool = True):
    try:
        from alpaca.trading.client import TradingClient
        from alpaca.trading.requests import MarketOrderRequest
        from alpaca.trading.enums import OrderSide, TimeInForce
    except Exception as e:
        print("alpaca-py library not installed:", e)
        return 2

    key = os.environ.get("ALPACA_API_KEY")
    secret = os.environ.get("ALPACA_SECRET_KEY")
    if not key or not secret:
        print("ALPACA_API_KEY and ALPACA_SECRET_KEY must be set in environment.")
        return 3

    client = TradingClient(key, secret, paper=paper)

    side_enum = OrderSide.BUY if side.lower() == "buy" else OrderSide.SELL
    req = MarketOrderRequest(symbol=symbol, qty=qty, side=side_enum, time_in_force=TimeInForce.DAY)

    try:
        order = client.submit_order(order_data=req)
        print("Order submitted:", order)
        return 0
    except Exception as exc:
        print("Order submission failed:", exc)
        return 4


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--symbol", default="AAPL")
    parser.add_argument("--qty", type=int, default=1)
    parser.add_argument("--side", choices=["buy", "sell"], default="buy")
    parser.add_argument("--dry-run", action="store_true", help="Do not submit, just print action")
    args = parser.parse_args()

    print("Placing paper order (dry-run=" + str(args.dry_run) + "):", args.side, args.qty, args.symbol)
    if args.dry_run:
        return 0

    return submit_order(args.symbol, args.qty, args.side, paper=True)


if __name__ == "__main__":
    sys.exit(main())
