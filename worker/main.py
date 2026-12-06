from __future__ import annotations

import asyncio
import os

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from worker.consumer import consume
from worker.pipeline import env_blob_connection_string, env_optuna_database_url


async def main() -> None:
    database_url = os.environ.get(
        "DATABASE_URL", "postgresql+asyncpg://optirun:optirun@localhost:5432/optirun"
    )
    redis = Redis.from_url(
        os.environ.get("REDIS_URL", "redis://localhost:6379/0"),
        decode_responses=True,
        socket_timeout=10,
    )
    engine = create_async_engine(database_url, pool_pre_ping=True)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    try:
        await consume(
            redis,
            sessions,
            env_optuna_database_url(),
            env_blob_connection_string(),
        )
    finally:
        await redis.aclose()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
