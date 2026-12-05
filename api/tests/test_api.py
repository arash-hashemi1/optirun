from datetime import UTC, datetime, timedelta

import jwt
import pytest
from httpx import AsyncClient

from app.config import settings
from app.schemas import LoginRequest, RunCreate


def test_login_and_run_validation() -> None:
    assert LoginRequest(username="alice_1").username == "alice_1"
    with pytest.raises(ValueError):
        LoginRequest(username="not valid")
    with pytest.raises(ValueError):
        RunCreate(
            name="test",
            scenario="step",
            search_space={"kp": [1, 0], "ki": [0, 1], "kd": [0, 1]},
            n_trials=3,
        )


def test_run_create_accepts_valid_ranges() -> None:
    run = RunCreate(
        name="test",
        scenario="hill",
        search_space={"kp": [0.1, 2], "ki": [0, 1], "kd": [0, 0.5]},
        n_trials=3,
    )
    assert run.n_trials == 3


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "token",
    [
        None,
        "not-a-jwt",
        jwt.encode(
            {"sub": "alice", "exp": datetime.now(UTC) - timedelta(hours=1)},
            settings.jwt_secret,
            algorithm="HS256",
        ),
        jwt.encode(
            {"sub": "alice", "exp": datetime.now(UTC) + timedelta(hours=1)},
            "a-different-test-secret-with-enough-length",
            algorithm="HS256",
        ),
    ],
    ids=["missing", "malformed", "expired", "wrong-secret"],
)
async def test_run_routes_reject_invalid_tokens(
    api_client: AsyncClient, token: str | None
) -> None:
    headers = {"Authorization": f"Bearer {token}"} if token is not None else {}
    response = await api_client.get("/api/v1/runs", headers=headers)
    assert response.status_code == 401
