import os
from dotenv import load_dotenv

load_dotenv()

ALPACA_API_KEY = os.getenv("ALPACA_API_KEY")
ALPACA_SECRET_KEY = os.getenv("ALPACA_SECRET_KEY")
DB_URL = os.getenv("DB_URL", "sqlite+aiosqlite:///./market_data.db")
SUBSCRIBE_SYMBOLS = os.getenv("SUBSCRIBE_SYMBOLS", "AAPL").split(",")
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
