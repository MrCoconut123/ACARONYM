import asyncio
import pytest
from app.models import RawEvent
from app.db import init_db, AsyncSessionLocal

@pytest.mark.asyncio
async def test_save_and_query_event(tmp_path, monkeypatch):
    # use sqlite file in tmp_path
    db_file = tmp_path / "test.db"
    monkeypatch.setenv("DB_URL", f"sqlite+aiosqlite:///{db_file}")
    await init_db()

    # directly write a RawEvent via session
    async with AsyncSessionLocal() as session:
        re = RawEvent(symbol="TEST", event_type="trade", raw='{"price":100}')
        session.add(re)
        await session.commit()
        await session.refresh(re)

    # read back
    async with AsyncSessionLocal() as session:
        q = await session.get(RawEvent, re.id)
        assert q is not None
        assert q.symbol == "TEST"
