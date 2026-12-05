import numpy as np
from optirun_sim import Gains, metrics, simulate


def test_flat_road_coasting_slows_down() -> None:
    signals = simulate(Gains(0, 0, 0), "step")
    assert signals["speed"][-1] < signals["speed"][0]


def test_command_is_saturated() -> None:
    signals = simulate(Gains(100, 0, 0), "step")
    assert np.max(np.abs(signals["command"])) <= 3.0


def test_metrics_for_synthetic_signals() -> None:
    signals = {
        "time": np.array([0.0, 1.0, 2.0]),
        "target_speed": np.full(3, 10.0),
        "speed": np.array([0.0, 10.0, 12.0]),
        "command": np.array([1.0, 1.0, 1.0]),
    }
    result = metrics(signals)
    assert result["iae"] == 6.0
    assert result["overshoot_pct"] == 20.0
    assert result["rise_time_s"] == 1.0
