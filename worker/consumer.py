from __future__ import annotations

import asyncio
import uuid
from typing import cast

from redis.asyncio import Redis
from redis.exceptions import ResponseError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from worker.pipeline import process_message_if_not_cancelled

STREAM = "trials"
GROUP = "workers"
CLAIM_IDLE_MS = 60_000


async def ensure_consumer_group(redis: Redis) -> None:
    try:
        await redis.xgroup_create(STREAM, GROUP, id="0-0", mkstream=True)
    except ResponseError as exc:
        if "BUSYGROUP" not in str(exc):
            raise


async def claim_idle_once(
    redis: Redis,
    consumer: str,
    sessions: async_sessionmaker[AsyncSession],
    optuna_database_url: str,
    blob_connection_string: str,
    min_idle_ms: int = CLAIM_IDLE_MS,
) -> int:
    claimed = cast(
        list[object],
        await redis.xautoclaim(
            STREAM, GROUP, consumer, min_idle_time=min_idle_ms, start_id="0-0", count=1
        ),
    )
    messages = cast(list[tuple[str, dict[str, str]]], claimed[1])
    for message_id, fields in messages:
        await process_message_if_not_cancelled(
            redis, message_id, fields, sessions, optuna_database_url, blob_connection_string
        )
    return len(messages)


async def process_new_once(
    redis: Redis,
    consumer: str,
    sessions: async_sessionmaker[AsyncSession],
    optuna_database_url: str,
    blob_connection_string: str,
    block_ms: int = 5_000,
) -> int:
    response = cast(
        list[tuple[str, list[tuple[str, dict[str, str]]]]],
        await redis.xreadgroup(GROUP, consumer, {STREAM: ">"}, count=1, block=block_ms),
    )
    if not response:
        return 0
    _, messages = response[0]
    for message_id, fields in messages:
        await process_message_if_not_cancelled(
            redis, message_id, fields, sessions, optuna_database_url, blob_connection_string
        )
    return len(messages)


async def consume(
    redis: Redis,
    sessions: async_sessionmaker[AsyncSession],
    optuna_database_url: str,
    blob_connection_string: str,
) -> None:
    consumer = f"worker-{uuid.uuid4()}"
    await ensure_consumer_group(redis)
    while True:
        claimed = await claim_idle_once(
            redis, consumer, sessions, optuna_database_url, blob_connection_string
        )
        if not claimed:
            await process_new_once(
                redis, consumer, sessions, optuna_database_url, blob_connection_string
            )
        await asyncio.sleep(0)
