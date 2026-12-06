import csv
import io
import json
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any, cast
from uuid import UUID

import httpx
from azure.core.exceptions import ResourceNotFoundError
from azure.storage.blob import BlobServiceClient
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette import EventSourceResponse, ServerSentEvent

from app.auth import current_user, issue_token
from app.db import engine, get_session
from app.models import Run, RunStatus, Trial, User
from app.redis_client import get_redis, redis_client
from app.schemas import (
    CostFunctionDraftOut,
    CostFunctionDraftRequest,
    LoginRequest,
    RunCreate,
    RunOut,
    RunPatch,
    SignalsOut,
    TrialOut,
)
from app.services.authz import owned_run
from app.services.rate_limit import enforce_user_minute_limit


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    yield
    await engine.dispose()
    await redis_client.aclose()


app = FastAPI(title="OptiRun API", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/v1/cost-functions/draft", response_model=CostFunctionDraftOut)
async def draft_cost_function(
    body: CostFunctionDraftRequest,
    user: User = Depends(current_user),
    redis: Redis = Depends(get_redis),
) -> CostFunctionDraftOut:
    await enforce_user_minute_limit(redis, str(user.id))
    base_url = os.environ.get("AGENT_URL", "http://localhost:8001").rstrip("/")
    internal_token = os.environ.get("AGENT_INTERNAL_TOKEN", "local-agent-token")
    try:
        async with httpx.AsyncClient(timeout=180) as client:
            response = await client.post(
                f"{base_url}/draft",
                headers={"X-Internal-Token": internal_token},
                json=body.model_dump(),
            )
    except httpx.RequestError as exc:
        raise HTTPException(status_code=503, detail="Drafting agent is unavailable") from exc
    if response.status_code >= 400:
        detail = response.json().get("detail", "Drafting agent rejected the request")
        raise HTTPException(status_code=response.status_code, detail=detail)
    return CostFunctionDraftOut.model_validate(response.json())


@app.post("/api/v1/auth/dev-login")
async def dev_login(
    body: LoginRequest, session: AsyncSession = Depends(get_session)
) -> dict[str, str]:
    user = await session.scalar(select(User).where(User.username == body.username))
    if user is None:
        user = User(username=body.username)
        session.add(user)
        await session.commit()
    return {"access_token": issue_token(body.username), "token_type": "bearer"}


@app.post("/api/v1/runs", response_model=RunOut, status_code=201)
async def create_run(
    body: RunCreate,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    redis: Redis = Depends(get_redis),
) -> Run:
    run = Run(owner_id=user.id, **body.model_dump())
    session.add(run)
    await session.commit()
    await session.refresh(run)
    for _ in range(run.n_trials):
        await redis.xadd("trials", {"run_id": str(run.id)})
    return run


@app.get("/api/v1/runs", response_model=list[RunOut])
async def list_runs(
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> list[Run]:
    result = await session.scalars(
        select(Run)
        .where(Run.owner_id == user.id)
        .order_by(Run.created_at.desc())
        .limit(limit)
        .offset(offset)
    )
    return list(result)


@app.get("/api/v1/runs/{run_id}", response_model=RunOut)
async def get_run(
    run_id: UUID, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> Run:
    return await owned_run(session, run_id, user)


@app.patch("/api/v1/runs/{run_id}", response_model=RunOut)
async def patch_run(
    run_id: UUID,
    body: RunPatch,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> Run:
    run = await owned_run(session, run_id, user)
    if run.status != RunStatus.queued:
        raise HTTPException(status_code=409, detail="Only queued runs can be edited")
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(run, key, value)
    await session.commit()
    await session.refresh(run)
    return run


@app.post("/api/v1/runs/{run_id}/cancel", response_model=RunOut)
async def cancel_run(
    run_id: UUID,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    redis: Redis = Depends(get_redis),
) -> Run:
    run = await owned_run(session, run_id, user)
    if run.status in {RunStatus.queued, RunStatus.running}:
        run.status = RunStatus.cancelled
        await session.commit()
        await session.refresh(run)
        await redis.set(f"cancel:{run_id}", "1", ex=86400)
    return run


@app.get("/api/v1/runs/{run_id}/trials", response_model=list[TrialOut])
async def list_trials(
    run_id: UUID, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> list[Trial]:
    await owned_run(session, run_id, user)
    result = await session.scalars(
        select(Trial).where(Trial.run_id == run_id).order_by(Trial.number)
    )
    return list(result)


@app.get("/api/v1/runs/{run_id}/signals", response_model=SignalsOut)
async def best_signals(
    run_id: UUID,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
) -> SignalsOut:
    await owned_run(session, run_id, user)
    connection_string = os.environ.get(
        "AZURE_STORAGE_CONNECTION_STRING",
        "DefaultEndpointsProtocol=http;AccountName=devstoreaccount1;"
        "AccountKey=Eby8vdM02xNOcqFlqUwJPLlmEtlCDXJ1OUzFT50uSRZ6IFsuFq2UVErCz4I6tq/K1SZFPTOtr/KBHBeksoGMGw==;"
        "BlobEndpoint=http://127.0.0.1:10000/devstoreaccount1;",
    )
    service = BlobServiceClient.from_connection_string(connection_string)
    try:
        content = (
            service.get_blob_client("runs", f"{run_id}/best_signals.csv").download_blob().readall()
        )
    except ResourceNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Best trial signals are not available") from exc
    finally:
        service.close()
    reader = csv.DictReader(io.StringIO(content.decode()))
    rows = list(reader)
    return SignalsOut(
        signals={name: [float(row[name]) for row in rows] for name in reader.fieldnames or []}
    )


@app.get("/api/v1/runs/{run_id}/events")
async def run_events(
    run_id: UUID,
    request: Request,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    redis: Redis = Depends(get_redis),
) -> EventSourceResponse:
    await owned_run(session, run_id, user)
    last_event_id = request.headers.get("last-event-id", "0-0|0-0")
    try:
        log_cursor, trial_cursor = last_event_id.split("|", maxsplit=1)
    except ValueError:
        log_cursor, trial_cursor = "0-0", "0-0"
    return EventSourceResponse(
        iter_run_events(redis, run_id, request, log_cursor, trial_cursor), ping=15
    )


async def iter_run_events(
    redis: Redis,
    run_id: UUID,
    request: Request,
    log_cursor: str,
    trial_cursor: str,
) -> AsyncIterator[ServerSentEvent]:
    cursors = {f"logs:{run_id}": log_cursor, f"trials:{run_id}": trial_cursor}
    while True:
        if await request.is_disconnected():
            return
        batches = cast(
            list[tuple[str, list[tuple[str, dict[str, str]]]]],
            await redis.xread(cast(Any, cursors), count=100, block=15000),
        )
        for stream, messages in batches:
            key = stream.decode() if isinstance(stream, bytes) else stream
            for event_id, fields in messages:
                event_id = event_id.decode() if isinstance(event_id, bytes) else event_id
                cursors[key] = event_id
                event_type = "log" if key.startswith("logs:") else "trial"
                event_data = {
                    name.decode() if isinstance(name, bytes) else name: value.decode()
                    if isinstance(value, bytes)
                    else value
                    for name, value in fields.items()
                }
                data = event_data.get("data")
                if data is None:
                    data = json.dumps(event_data)
                else:
                    try:
                        json.loads(data)
                    except (TypeError, json.JSONDecodeError):
                        data = json.dumps(event_data)
                yield ServerSentEvent(
                    data=data,
                    event=event_type,
                    id=f"{cursors[f'logs:{run_id}']}|{cursors[f'trials:{run_id}']}",
                )
