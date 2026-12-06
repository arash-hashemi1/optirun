from __future__ import annotations

import os
import secrets
from typing import Literal

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

from .drafting import DraftValidationError, draft_cost

app = FastAPI(title="OptiRun Agent")


class DraftRequest(BaseModel):
    goal: str = Field(min_length=3, max_length=1000)
    scenario: Literal["step", "hill", "stop_and_go"]


class DraftResponse(BaseModel):
    code: str
    explanation: str
    cited_sections: list[str]


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/draft", response_model=DraftResponse)
def draft(
    body: DraftRequest,
    internal_token: str | None = Header(default=None, alias="X-Internal-Token"),
) -> DraftResponse:
    expected = os.environ.get("AGENT_INTERNAL_TOKEN", "local-agent-token")
    if not internal_token or not secrets.compare_digest(internal_token, expected):
        raise HTTPException(status_code=401, detail="Invalid internal token")
    try:
        return DraftResponse.model_validate(draft_cost(body.goal, body.scenario))
    except DraftValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
