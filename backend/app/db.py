import os

from sqlalchemy import (
    JSON,
    Column,
    DateTime,
    LargeBinary,
    MetaData,
    String,
    Table,
    func,
)
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

engine = create_async_engine(
    os.getenv("DATABASE_URL", "sqlite+aiosqlite:///sentinel.db"), poolclass=NullPool
)
metadata = MetaData()
runs = Table(
    "runs",
    metadata,
    Column("id", String, primary_key=True),
    Column("created", DateTime, server_default=func.now()),
    Column("status", String),
    Column("request", JSON),
    Column("result", JSON),
)
credentials = Table(
    "credentials",
    metadata,
    Column("origin", String, primary_key=True),
    Column("alias", String, primary_key=True),
    Column("payload", LargeBinary),
)


async def init():
    async with engine.begin() as db:
        await db.run_sync(metadata.create_all)
