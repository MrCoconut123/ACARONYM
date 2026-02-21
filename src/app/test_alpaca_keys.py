import os
import sys

key = os.environ.get("ALPACA_API_KEY")
secret = os.environ.get("ALPACA_SECRET_KEY")
if not key or not secret:
    print("Missing env vars")
    sys.exit(1)

print("Using provided ALPACA_API_KEY (hidden) and ALPACA_SECRET_KEY (hidden)")

try:
    from alpaca.data.historical.stock import StockHistoricalDataClient
    from alpaca.data.requests import StockLatestBarRequest
except Exception as e:
    print("alpaca-py import error:", e)
    sys.exit(2)

for sandbox in (False, True):
    print("Testing sandbox=", sandbox)
    try:
        client = StockHistoricalDataClient(api_key=key, secret_key=secret, sandbox=sandbox)
        req = StockLatestBarRequest(symbol_or_symbols=["AAPL"])
        resp = client.get_stock_latest_bar(req)
        print("Success (sandbox=", sandbox, ") ->", resp)
        sys.exit(0)
    except Exception as e:
        print("Error (sandbox=", sandbox, ") ->", e)

print("Both live and sandbox failed")
sys.exit(3)
