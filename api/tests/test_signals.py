from __future__ import annotations

from uuid import UUID

from azure.core.exceptions import ResourceExistsError
from azure.storage.blob import BlobServiceClient
from httpx import AsyncClient

AZURITE_CONNECTION = (
    "DefaultEndpointsProtocol=http;AccountName=devstoreaccount1;"
    "AccountKey=Eby8vdM02xNOcqFlqUwJPLlmEtlCDXJ1OUzFT50uSRZ6IFsuFq2UVErCz4I6tq/K1SZFPTOtr/KBHBeksoGMGw==;"
    "BlobEndpoint=http://127.0.0.1:10000/devstoreaccount1;"
)


async def test_best_signals_route_reads_azurite_blob(api_client: AsyncClient) -> None:
    login = await api_client.post("/api/v1/auth/dev-login", json={"username": "signals_owner"})
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    created = await api_client.post(
        "/api/v1/runs",
        headers=headers,
        json={
            "name": "signals",
            "scenario": "step",
            "search_space": {"kp": [0, 1], "ki": [0, 1], "kd": [0, 1]},
            "n_trials": 1,
        },
    )
    run_id = UUID(created.json()["id"])
    service = BlobServiceClient.from_connection_string(AZURITE_CONNECTION)
    container = service.get_container_client("runs")
    try:
        container.create_container()
    except ResourceExistsError:
        pass
    service.get_blob_client("runs", f"{run_id}/best_signals.csv").upload_blob(
        "time,target_speed,speed,command\n0,20,18,1\n1,30,29,2\n", overwrite=True
    )
    service.close()

    response = await api_client.get(f"/api/v1/runs/{run_id}/signals", headers=headers)
    assert response.status_code == 200
    assert response.json() == {
        "signals": {
            "time": [0.0, 1.0],
            "target_speed": [20.0, 30.0],
            "speed": [18.0, 29.0],
            "command": [1.0, 2.0],
        }
    }
