from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Run, User


async def owned_run(session: AsyncSession, run_id: UUID, user: User) -> Run:
    run = await session.scalar(select(Run).where(Run.id == run_id, Run.owner_id == user.id))
    if run is None:
        raise HTTPException(status_code=404, detail="Run not found")
    return run
