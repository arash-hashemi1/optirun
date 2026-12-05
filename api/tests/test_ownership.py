from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.models import Run, User
from app.services.authz import owned_run


class MemorySession:
    def __init__(self, run: Run) -> None:
        self.run = run

    async def scalar(self, statement: object) -> Run | None:
        params = statement.compile().params  # type: ignore[attr-defined]
        run_id = next(value for key, value in params.items() if "id" in key and "owner" not in key)
        owner_id = next(value for key, value in params.items() if "owner_id" in key)
        return self.run if run_id == self.run.id and owner_id == self.run.owner_id else None


@pytest.mark.asyncio
async def test_non_owner_cannot_read_patch_or_cancel() -> None:
    owner = User(id=uuid4(), username="alice")
    other_user = User(id=uuid4(), username="bob")
    run = Run(
        id=uuid4(),
        owner_id=owner.id,
        name="private",
        scenario="step",
        search_space={},
        n_trials=2,
    )
    session = MemorySession(run)

    assert await owned_run(session, run.id, owner) is run
    for _action in ("read", "patch", "cancel"):
        with pytest.raises(HTTPException) as error:
            await owned_run(session, run.id, other_user)
        assert error.value.status_code == 404
