from __future__ import annotations

import os

import pytest
from agent.app.drafting import LLMResult, build_graph
from agent.app.embeddings import FakeEmbedder, Section, make_embedder
from agent.app.retrieval import load_document_sections

VALID_COST = """import numpy as np

def cost(signals):
    return float(np.sum(np.abs(signals["target_speed"] - signals["speed"])))
"""


class SequenceLLM:
    def __init__(self, responses: list[LLMResult]):
        self.responses = responses
        self.errors: list[str] = []

    def draft(
        self, goal: str, scenario: str, sections: list[Section], error: str = ""
    ) -> LLMResult:
        del goal, scenario, sections
        self.errors.append(error)
        return self.responses.pop(0)


def response(code: str) -> LLMResult:
    return {"code": code, "explanation": "A test draft"}


def test_graph_retries_after_invalid_cost_source() -> None:
    llm = SequenceLLM([response("import os\ndef cost(signals): return 0"), response(VALID_COST)])
    graph = build_graph(llm, lambda _goal: [Section("Metrics", "Overshoot definition")])
    result = graph.invoke({"goal": "reduce overshoot", "scenario": "step", "retries": 0})

    assert result["code"] == VALID_COST
    assert len(llm.errors) == 2
    assert "Only math and numpy" in llm.errors[1]
    assert result["cited_sections"] == ["Metrics"]


def test_graph_rejects_undocumented_signal_names_after_retries() -> None:
    invalid = 'def cost(signals): return float(signals["throttle"][0])'
    llm = SequenceLLM([response(invalid), response(invalid), response(invalid)])
    graph = build_graph(llm, lambda _goal: [])
    result = graph.invoke({"goal": "use throttle", "scenario": "step", "retries": 0})

    assert len(llm.errors) == 3
    assert "Undocumented signal name(s): throttle" in result["error"]


def test_retrieval_ranks_overshoot_document_section() -> None:
    from agent.app.embeddings import rank_sections

    sections = load_document_sections()
    ranked = rank_sections("minimize overshoot", sections, FakeEmbedder(), limit=1)
    assert ranked[0].heading == "Metrics"


def test_fake_embedder_is_deterministic_and_384_dimensions() -> None:
    embedder = make_embedder("fake")
    first = embedder.embed("speed overshoot")
    assert first == embedder.embed("speed overshoot")
    assert len(first) == 384


@pytest.mark.real_model
@pytest.mark.skipif(os.environ.get("RUN_REAL_EMBEDDER") != "1", reason="local model check only")
def test_real_fastembed_model_locally_only() -> None:
    embedder = make_embedder("fastembed")
    assert len(embedder.embed("reduce speed overshoot")) == 384
