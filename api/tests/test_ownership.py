from uuid import uuid4

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_non_owner_cannot_read_patch_or_cancel(api_client: AsyncClient) -> None:
    suffix = uuid4().hex
    owner_login = await api_client.post(
        "/api/v1/auth/dev-login", json={"username": f"owner_{suffix}"}
    )
    other_login = await api_client.post(
        "/api/v1/auth/dev-login", json={"username": f"other_{suffix}"}
    )
    owner_headers = {"Authorization": f"Bearer {owner_login.json()['access_token']}"}
    other_headers = {"Authorization": f"Bearer {other_login.json()['access_token']}"}
    created = await api_client.post(
        "/api/v1/runs",
        headers=owner_headers,
        json={
            "name": "private",
            "scenario": "step",
            "search_space": {"kp": [0, 1], "ki": [0, 1], "kd": [0, 1]},
            "n_trials": 2,
        },
    )
    run_id = created.json()["id"]

    read = await api_client.get(f"/api/v1/runs/{run_id}", headers=other_headers)
    patch = await api_client.patch(
        f"/api/v1/runs/{run_id}", headers=other_headers, json={"name": "stolen"}
    )
    cancel = await api_client.post(
        f"/api/v1/runs/{run_id}/cancel", headers=other_headers
    )

    assert created.status_code == 201
    assert read.status_code == patch.status_code == cancel.status_code == 404
