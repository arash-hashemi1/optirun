from __future__ import annotations

import asyncio
import time
from uuid import uuid4

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_compose_run_completes_end_to_end() -> None:
    """Submit through the Compose API and wait for its real worker and stores."""
    async with AsyncClient(base_url="http://localhost:8000", timeout=10.0) as client:
        suffix = uuid4().hex
        login = await client.post(
            "/api/v1/auth/dev-login", json={"username": f"compose_e2e_{suffix}"}
        )
        assert login.status_code == 200
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        created = await client.post(
            "/api/v1/runs",
            headers=headers,
            json={
                "name": "compose-e2e",
                "scenario": "step",
                "search_space": {"kp": [0.01, 0.2], "ki": [0.0, 0.1], "kd": [0.0, 0.05]},
                "n_trials": 1,
            },
        )
        assert created.status_code == 201
        run_id = created.json()["id"]
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            response = await client.get(f"/api/v1/runs/{run_id}", headers=headers)
            assert response.status_code == 200
            run = response.json()
            if run["status"] in {"succeeded", "failed", "cancelled"}:
                break
            await asyncio.sleep(0.25)
        else:
            pytest.fail(f"Compose run {run_id} did not finish within 60 seconds")

        assert run["status"] == "succeeded"
        trials = await client.get(f"/api/v1/runs/{run_id}/trials", headers=headers)
        assert trials.status_code == 200
        assert len(trials.json()) == 1
        assert trials.json()[0]["state"] == "complete"
