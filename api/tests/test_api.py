from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient

from app.auth import DevAuthProvider
from app.config import settings
from app.main import app
from app.schemas import LoginRequest, RunCreate


def test_auth_rejects_malformed_and_expired_tokens() -> None:
    provider = DevAuthProvider()
    with pytest.raises(HTTPException) as malformed:
        provider.subject("not-a-jwt")
    assert malformed.value.status_code == 401
    expired = jwt.encode(
        {"sub": "alice", "exp": datetime.now(UTC) - timedelta(hours=1)},
        settings.jwt_secret,
        algorithm="HS256",
    )
    with pytest.raises(HTTPException) as invalid:
        provider.subject(expired)
    assert invalid.value.status_code == 401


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
async def test_run_routes_require_bearer_token() -> None:
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.get("/api/v1/runs")
    assert response.status_code == 401
