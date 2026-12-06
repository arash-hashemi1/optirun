from __future__ import annotations

import json
from uuid import UUID

import pytest
from azure.storage.blob import BlobServiceClient
from httpx import AsyncClient
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from worker.consumer import (
    claim_idle_once,
    ensure_consumer_group,
    process_new_once,
)

from app.main import iter_run_events
from app.models import Run, RunStatus, Trial

AZURITE_CONNECTION = (
    "DefaultEndpointsProtocol=http;AccountName=devstoreaccount1;"
    "AccountKey=Eby8vdM02xNOcqFlqUwJPLlmEtlCDXJ1OUzFT50uSRZ6IFsuFq2UVErCz4I6tq/K1SZFPTOtr/KBHBeksoGMGw==;"
    "BlobEndpoint=http://127.0.0.1:10000/devstoreaccount1;"
)


async def create_run(
    api_client: AsyncClient, trials: int = 2
) -> tuple[dict[str, str], dict[str, str]]:
    login = await api_client.post("/api/v1/auth/dev-login", json={"username": "pipeline_owner"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    response = await api_client.post(
        "/api/v1/runs",
        headers=headers,
        json={
            "name": "pipeline",
            "scenario": "step",
            "search_space": {"kp": [0.01, 0.2], "ki": [0.0, 0.1], "kd": [0.0, 0.05]},
            "n_trials": trials,
        },
    )
    assert response.status_code == 201
    return response.json(), headers


@pytest.mark.asyncio
async def test_two_trial_run_reclaims_job_and_writes_events_and_blobs(
    api_client: AsyncClient, test_redis: Redis, test_database_url: str
) -> None:
    run, _ = await create_run(api_client)
    run_id = UUID(run["id"])
    await ensure_consumer_group(test_redis)
    session_engine = create_async_engine(test_database_url)
    sessions = async_sessionmaker(session_engine, expire_on_commit=False, class_=AsyncSession)
    try:
        claimed_dead = await test_redis.xreadgroup(
            "workers", "dead-worker", {"trials": ">"}, count=1
        )
        assert len(claimed_dead[0][1]) == 1
        assert (
            await claim_idle_once(
                test_redis,
                "replacement-worker",
                sessions,
                test_database_url.replace("postgresql+asyncpg://", "postgresql+psycopg://"),
                AZURITE_CONNECTION,
                min_idle_ms=0,
            )
            == 1
        )
        assert (
            await process_new_once(
                test_redis,
                "replacement-worker",
                sessions,
                test_database_url.replace("postgresql+asyncpg://", "postgresql+psycopg://"),
                AZURITE_CONNECTION,
                block_ms=1,
            )
            == 1
        )
        async with sessions() as session:
            stored_run = await session.get(Run, run_id)
            stored_trials = list(await session.scalars(select(Trial).where(Trial.run_id == run_id)))
            assert stored_run is not None and stored_run.status == RunStatus.succeeded
            assert stored_run.best_cost is not None and stored_run.best_params is not None
            assert len(stored_trials) == 2
            assert all(trial.state == "complete" for trial in stored_trials)
        assert await test_redis.xlen(f"logs:{run_id}") >= 10
        assert await test_redis.xlen(f"trials:{run_id}") == 2
        service = BlobServiceClient.from_connection_string(AZURITE_CONNECTION)
        log_text = (
            service.get_blob_client("runs", f"{run_id}/pipeline.log")
            .download_blob()
            .readall()
            .decode()
        )
        signal_text = (
            service.get_blob_client("runs", f"{run_id}/best_signals.csv")
            .download_blob()
            .readall()
            .decode()
        )
        assert '"step":"prepare"' in log_text
        assert '"step":"summarize"' in log_text
        assert signal_text.startswith("time,target_speed,speed,command")
        service.close()
    finally:
        await session_engine.dispose()


@pytest.mark.asyncio
async def test_cancelled_run_jobs_are_skipped_and_acked(
    api_client: AsyncClient, test_redis: Redis, test_database_url: str
) -> None:
    run, headers = await create_run(api_client, trials=3)
    run_id = run["id"]
    response = await api_client.post(f"/api/v1/runs/{run_id}/cancel", headers=headers)
    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"
    await ensure_consumer_group(test_redis)
    session_engine = create_async_engine(test_database_url)
    sessions = async_sessionmaker(session_engine, expire_on_commit=False, class_=AsyncSession)
    try:
        for _ in range(3):
            assert (
                await process_new_once(
                    test_redis,
                    "cancel-worker",
                    sessions,
                    test_database_url.replace("postgresql+asyncpg://", "postgresql+psycopg://"),
                    AZURITE_CONNECTION,
                    block_ms=1,
                )
                == 1
            )
        async with sessions() as session:
            stored_trials = list(
                await session.scalars(select(Trial).where(Trial.run_id == UUID(run_id)))
            )
            assert stored_trials == []
        pending = await test_redis.xpending("trials", "workers")
        assert pending["pending"] == 0
    finally:
        await session_engine.dispose()
    assert await test_redis.get(f"cancel:{run_id}") == "1"
    assert await test_redis.xlen("trials") == 3


@pytest.mark.asyncio
async def test_run_events_streams_log_and_non_owner_gets_404(
    api_client: AsyncClient, test_redis: Redis
) -> None:
    run, headers = await create_run(api_client, trials=1)
    run_id = run["id"]
    await test_redis.xadd(f"logs:{run_id}", {"data": json.dumps({"step": "prepare"})})
    await test_redis.xadd(f"trials:{run_id}", {"data": json.dumps({"number": 0})})
    log_messages = await test_redis.xrange(f"logs:{run_id}")
    trial_messages = await test_redis.xrange(f"trials:{run_id}")

    class StopAfterEvent:
        async def is_disconnected(self) -> bool:
            return False

    event_generator = iter_run_events(
        test_redis,
        UUID(run_id),
        StopAfterEvent(),  # type: ignore[arg-type]
        "0-0",
        "0-0",
    )
    event = await anext(event_generator)
    assert event.event == "log"
    assert "prepare" in str(event.data)
    assert event.id == f"{log_messages[0][0]}|0-0"
    trial_event = await anext(event_generator)
    assert trial_event.event == "trial"
    assert '"number": 0' in str(trial_event.data)
    assert trial_event.id == f"{log_messages[0][0]}|{trial_messages[0][0]}"
    await event_generator.aclose()

    other_login = await api_client.post(
        "/api/v1/auth/dev-login", json={"username": "pipeline_other"}
    )
    other_headers = {"Authorization": f"Bearer {other_login.json()['access_token']}"}
    other_response = await api_client.get(f"/api/v1/runs/{run_id}/events", headers=other_headers)
    assert other_response.status_code == 404
