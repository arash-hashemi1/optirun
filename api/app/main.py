from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import current_user, issue_token
from app.db import engine, get_session
from app.models import Base, Run, RunStatus, Trial, User
from app.schemas import LoginRequest, RunCreate, RunOut, RunPatch, TrialOut
from app.services.authz import owned_run


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


app = FastAPI(title="OptiRun API", version="0.1.0", lifespan=lifespan)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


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
) -> Run:
    run = Run(owner_id=user.id, **body.model_dump())
    session.add(run)
    await session.commit()
    await session.refresh(run)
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
    run_id: UUID, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)
) -> Run:
    run = await owned_run(session, run_id, user)
    if run.status in {RunStatus.queued, RunStatus.running}:
        run.status = RunStatus.cancelled
        await session.commit()
        await session.refresh(run)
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
