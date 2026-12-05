from __future__ import annotations

import asyncio
import os
import subprocess
import uuid
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import asyncpg
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.db import get_session
from app.main import app

ROOT = Path(__file__).resolve().parents[2]
ADMIN_DATABASE_URL = os.getenv(
    "TEST_DATABASE_ADMIN_URL", "postgresql://optirun:optirun@localhost:5432/postgres"
)


@pytest.fixture(scope="session")
def test_database_url() -> Iterator[str]:
    database_name = f"optirun_test_{uuid.uuid4().hex[:12]}"
    admin_url = ADMIN_DATABASE_URL.rsplit("/", 1)[0] + "/postgres"

    async def create_database() -> None:
        connection = await asyncpg.connect(admin_url)
        try:
            await connection.execute(f'CREATE DATABASE "{database_name}"')
        finally:
            await connection.close()

    asyncio.run(create_database())
    async_url = ADMIN_DATABASE_URL.rsplit("/", 1)[0] + f"/{database_name}"
    environment = os.environ.copy()
    environment["DATABASE_URL"] = async_url.replace("postgresql://", "postgresql+asyncpg://")
    subprocess.run(
        [
            "uv", "run", "--package", "optirun-api", "python", "-m", "alembic",
            "-c", "api/alembic.ini", "upgrade", "head",
        ],
        cwd=ROOT,
        env=environment,
        check=True,
    )
    yield environment["DATABASE_URL"]

    async def drop_database() -> None:
        connection = await asyncpg.connect(admin_url)
        try:
            await connection.execute(
                "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = $1",
                database_name,
            )
            await connection.execute(f'DROP DATABASE "{database_name}"')
        finally:
            await connection.close()

    asyncio.run(drop_database())


@pytest_asyncio.fixture
async def api_client(test_database_url: str) -> AsyncIterator[AsyncClient]:
    engine = create_async_engine(test_database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with engine.begin() as connection:
        await connection.execute(text("TRUNCATE trials, runs, users CASCADE"))

    async def test_session() -> AsyncIterator[AsyncSession]:
        async with sessions() as session:
            yield session

    app.dependency_overrides[get_session] = test_session
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test"
        ) as client:
            yield client
    finally:
        app.dependency_overrides.pop(get_session, None)
        await engine.dispose()
