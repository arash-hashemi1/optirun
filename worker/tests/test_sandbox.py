from __future__ import annotations

import numpy as np
import pytest
from worker.sandbox import (
    DEFAULT_COST_SOURCE,
    SandboxError,
    SandboxTimeout,
    evaluate_cost,
    validate_source,
)


def signals() -> dict[str, np.ndarray]:
    return {
        "time": np.array([0.0, 1.0, 2.0]),
        "target_speed": np.array([10.0, 10.0, 10.0]),
        "speed": np.array([0.0, 10.0, 12.0]),
        "command": np.array([1.0, 1.0, 1.0]),
    }


def test_default_and_custom_cost_run_in_subprocess() -> None:
    assert evaluate_cost(DEFAULT_COST_SOURCE, signals()) == pytest.approx(10.1)
    source = "def cost(signals):\n    return float(signals['speed'][-1])"
    assert evaluate_cost(source, signals()) == 12.0


@pytest.mark.parametrize(
    "source",
    [
        "import os\ndef cost(signals): return 0",
        "def cost(signals): return open('/etc/passwd').read()",
        "def cost(signals): return signals.__class__",
    ],
)
def test_rejects_disallowed_code(source: str) -> None:
    with pytest.raises(SandboxError):
        validate_source(source)


def test_cost_times_out() -> None:
    source = "def cost(signals):\n    while True: pass"
    with pytest.raises(SandboxTimeout):
        evaluate_cost(source, signals(), timeout=0.1)
