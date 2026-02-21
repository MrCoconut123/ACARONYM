import asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from .config import DB_URL
import os
from .models import Base

engine = create_async_engine(DB_URL, echo=False, future=True)
AsyncSessionLocal = sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

async def init_db():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

# helper to get session (async context manager)
async def get_session():
    async with AsyncSessionLocal() as session:
        yield session

# synchronous helper for simple scripts/tests
def sync_init_db():
    import sqlalchemy
    # read DB URL at call-time so tests can override via environment
    db_url = os.environ.get("DB_URL") or str(DB_URL)
    sync_url = str(db_url).replace("+aiosqlite", "")
    sync_engine = sqlalchemy.create_engine(sync_url, future=True)
    Base.metadata.create_all(sync_engine)
