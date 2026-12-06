from __future__ import annotations

import ast
import json
import os
from collections.abc import Callable
from typing import Any, NotRequired, Protocol, TypedDict

import httpx
from langgraph.graph import END, START, StateGraph
from optirun_sim import Gains, simulate
from worker.sandbox import SandboxError, SandboxTimeout, evaluate_cost, validate_source

from .embeddings import Section, make_embedder
from .retrieval import retrieve_sections

DOCUMENTED_SIGNALS = {"time", "target_speed", "speed", "command"}
MAX_RETRIES = 2


class DraftState(TypedDict):
    goal: str
    scenario: str
    sections: NotRequired[list[Section]]
    code: NotRequired[str]
    explanation: NotRequired[str]
    cited_sections: NotRequired[list[str]]
    error: NotRequired[str]
    retries: NotRequired[int]


class LLMResult(TypedDict):
    code: str
    explanation: str


class DraftLLM(Protocol):
    def draft(
        self, goal: str, scenario: str, sections: list[Section], error: str = ""
    ) -> LLMResult: ...


class DraftValidationError(ValueError):
    pass


class FakeLLM:
    def draft(
        self, goal: str, scenario: str, sections: list[Section], error: str = ""
    ) -> LLMResult:
        del scenario, sections, error
        normalized = goal.lower()
        if "overshoot" in normalized:
            code = """import numpy as np

def cost(signals):
    final_target = float(signals["target_speed"][-1])
    return float(np.max(np.maximum(signals["speed"] - final_target, 0.0)))
"""
            explanation = "Penalizes speed above the final target to reduce overshoot."
        elif "smooth" in normalized or "control" in normalized:
            code = """import numpy as np

def cost(signals):
    changes = np.diff(signals["command"])
    return float(np.sum(changes ** 2))
"""
            explanation = "Penalizes changes in acceleration command to favor smooth control."
        else:
            code = """import numpy as np

def cost(signals):
    error = np.abs(signals["target_speed"] - signals["speed"])
    effort = signals["command"] ** 2
    tracking = np.trapezoid(error, signals["time"])
    control = np.trapezoid(effort, signals["time"])
    return float(tracking + 0.05 * control)
"""
            explanation = "Balances speed tracking error with control effort."
        return {"code": code, "explanation": explanation}


class OllamaLLM:
    def __init__(self) -> None:
        self.url = os.environ.get("OLLAMA_URL", "http://localhost:11434").rstrip("/")
        self.model = os.environ.get("OLLAMA_MODEL", "qwen2.5-coder:7b")

    def draft(
        self, goal: str, scenario: str, sections: list[Section], error: str = ""
    ) -> LLMResult:
        references = "\n\n".join(f"## {item.heading}\n{item.content}" for item in sections)
        prompt = (
            "Write a Python cost(signals) function using only the documented signal names. "
            "Return JSON with string fields code and explanation. "
            "Only import math or numpy as np.\n"
            f"Scenario: {scenario}\nGoal: {goal}\nPrevious validation error: {error}\n"
            f"Documentation:\n{references}"
        )
        response = httpx.post(
            f"{self.url}/api/generate",
            json={"model": self.model, "prompt": prompt, "stream": False, "format": "json"},
            timeout=120,
        )
        response.raise_for_status()
        payload = json.loads(response.json()["response"])
        return {"code": str(payload["code"]), "explanation": str(payload["explanation"])}


def make_llm() -> FakeLLM | OllamaLLM:
    provider = os.environ.get("LLM_PROVIDER", "fake")
    if provider == "fake":
        return FakeLLM()
    if provider == "ollama":
        return OllamaLLM()
    raise ValueError(f"Unknown LLM provider: {provider}")


def _validate_draft(code: str) -> None:
    validate_source(code)
    tree = ast.parse(code)
    used_signals = {
        node.slice.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Subscript)
        and isinstance(node.value, ast.Name)
        and node.value.id == "signals"
        and isinstance(node.slice, ast.Constant)
        and isinstance(node.slice.value, str)
    }
    undocumented = used_signals - DOCUMENTED_SIGNALS
    if undocumented:
        raise SandboxError(f"Undocumented signal name(s): {', '.join(sorted(undocumented))}")
    if any(
        isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "signals"
        for node in ast.walk(tree)
    ):
        raise SandboxError("Access signals by documented names only")
    signals = simulate(Gains(0.0, 0.0, 0.0), "step")
    evaluate_cost(code, signals)


def build_graph(
    llm: DraftLLM | None = None,
    retriever: Callable[[str], list[Section]] | None = None,
) -> Any:
    selected_llm = llm or make_llm()
    retrieve = retriever or (lambda goal: retrieve_sections(goal, make_embedder()))

    def retrieve_node(state: DraftState) -> dict[str, list[Section]]:
        return {"sections": retrieve(state["goal"])}

    def draft_node(state: DraftState) -> dict[str, object]:
        result = selected_llm.draft(
            state["goal"],
            state["scenario"],
            state.get("sections", []),
            state.get("error", ""),
        )
        return {
            "code": result["code"],
            "explanation": result["explanation"],
            "cited_sections": [section.heading for section in state.get("sections", [])],
        }

    def validate_node(state: DraftState) -> dict[str, object]:
        try:
            _validate_draft(state["code"])
            return {"error": ""}
        except (SandboxError, SandboxTimeout, ValueError) as exc:
            return {"error": str(exc), "retries": state.get("retries", 0) + 1}

    def after_validation(state: DraftState) -> str:
        if state.get("error") and state.get("retries", 0) <= MAX_RETRIES:
            return "draft"
        return END

    graph = StateGraph(DraftState)
    graph.add_node("retrieve", retrieve_node)
    graph.add_node("draft", draft_node)
    graph.add_node("validate", validate_node)
    graph.add_edge(START, "retrieve")
    graph.add_edge("retrieve", "draft")
    graph.add_edge("draft", "validate")
    graph.add_conditional_edges("validate", after_validation, {"draft": "draft", END: END})
    return graph.compile()


def draft_cost(goal: str, scenario: str) -> dict[str, object]:
    result = build_graph().invoke({"goal": goal, "scenario": scenario, "retries": 0})
    if result.get("error"):
        raise DraftValidationError(str(result["error"]))
    return {
        "code": result["code"],
        "explanation": result["explanation"],
        "cited_sections": result["cited_sections"],
    }
