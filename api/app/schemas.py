from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=128, pattern=r"^[a-zA-Z0-9_.-]+$")


class RunCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    scenario: Literal["step", "hill", "stop_and_go"]
    search_space: dict[str, list[float]]
    n_trials: int = Field(ge=1, le=10000)
    cost_function_source: str | None = None
    generated_by_agent: bool = False

    @field_validator("search_space")
    @classmethod
    def valid_search_space(cls, value: dict[str, list[float]]) -> dict[str, list[float]]:
        if set(value) != {"kp", "ki", "kd"} or any(
            len(bounds) != 2 or bounds[0] < 0 or bounds[0] >= bounds[1] for bounds in value.values()
        ):
            raise ValueError(
                "search_space must define positive increasing [low, high] bounds for kp, ki, kd"
            )
        return value


class RunPatch(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    n_trials: int | None = Field(default=None, ge=1, le=10000)


class RunOut(BaseModel):
    id: UUID
    owner_id: UUID
    name: str
    scenario: str
    search_space: dict[str, list[float]]
    n_trials: int
    cost_function_source: str | None
    generated_by_agent: bool
    status: str
    best_cost: float | None
    best_params: dict[str, float] | None
    created_at: datetime
    model_config = {"from_attributes": True}


class TrialOut(BaseModel):
    id: UUID
    run_id: UUID
    number: int
    params: dict[str, float]
    cost: float | None
    metrics: dict[str, float] | None
    state: str
    created_at: datetime
    model_config = {"from_attributes": True}


class SignalsOut(BaseModel):
    signals: dict[str, list[float]]


class CostFunctionDraftRequest(BaseModel):
    goal: str = Field(min_length=3, max_length=1000)
    scenario: Literal["step", "hill", "stop_and_go"]


class CostFunctionDraftOut(BaseModel):
    code: str
    explanation: str
    cited_sections: list[str]
