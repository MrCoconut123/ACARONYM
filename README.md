# Market Annotator — Minimal Scaffold

## What this repo contains
- Async Alpaca market data ingest (WebSocket) saving raw events to SQLite.
- Simple annotation CLI to add labels for raw events.
- Export to JSONL for downstream ML.
- Basic unit tests with pytest.

## Quick start (local)
1. Copy `.env.example` to `.env` and fill your Alpaca keys and DB url:
   ```
   cp .env.example .env
   ```

2. Create a venv and install:
   ```
   python -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

3. Run the ingest (this listens to Alpaca for the symbols in `SUBSCRIBE_SYMBOLS`):
   ```
   python -m app.ingest
   ```

4. Annotate an event (run in another terminal):
   ```
   python -m app.annotate --list 10
   python -m app.annotate --id 3 --label spike --note "large jump around 11:03"
   ```

5. Export annotations:
   ```
   python -m app.export_jsonl --out annotated.jsonl
   ```

## Tests
```
pytest -q
```

## Docker
```
docker build -t market-annotator .
docker run --env-file .env market-annotator
```

## Notes
- This is a starter scaffold. Add reconnect/backoff, batching, and production-grade monitoring before using with production keys.
