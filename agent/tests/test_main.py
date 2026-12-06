import agent.app.main as agent_main
from fastapi.testclient import TestClient


def test_draft_requires_shared_internal_token(monkeypatch) -> None:
    monkeypatch.setenv("AGENT_INTERNAL_TOKEN", "test-agent-token")
    monkeypatch.setattr(
        agent_main,
        "draft_cost",
        lambda goal, scenario: {
            "code": "def cost(signals): return 0",
            "explanation": f"For {goal} in {scenario}",
            "cited_sections": ["Metrics"],
        },
    )
    client = TestClient(agent_main.app)
    body = {"goal": "reduce overshoot", "scenario": "step"}

    unauthorized = client.post("/draft", json=body)
    authorized = client.post("/draft", json=body, headers={"X-Internal-Token": "test-agent-token"})

    assert unauthorized.status_code == 401
    assert authorized.status_code == 200
    assert authorized.json()["cited_sections"] == ["Metrics"]
