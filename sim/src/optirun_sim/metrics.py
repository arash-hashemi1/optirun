from __future__ import annotations

import numpy as np

DEFAULT_COST_WEIGHTS = {"iae": 1.0, "overshoot": 0.2, "control_effort": 0.05}


def metrics(signals: dict[str, np.ndarray]) -> dict[str, float]:
    time = signals["time"]
    target = signals["target_speed"]
    speed = signals["speed"]
    command = signals["command"]
    error = np.abs(target - speed)
    final_target = float(target[-1])
    initial_target = float(target[0])
    target_excursion = float(np.ptp(target))
    step_size = max(target_excursion, 1e-9) if target_excursion else max(abs(final_target), 1e-9)
    overshoot = max(0.0, (float(np.max(speed)) - final_target) / step_size * 100.0)
    rise_threshold = (
        initial_target + 0.9 * target_excursion
        if target_excursion
        else 0.9 * final_target
    )
    rising = np.flatnonzero(speed >= rise_threshold)
    rise_time = float(time[rising[0]] - time[0]) if rising.size else float(time[-1] - time[0])
    band = max(abs(final_target) * 0.02, 0.1)
    outside = np.flatnonzero(np.abs(speed - final_target) > band)
    settling_time = (
        float(time[outside[-1] + 1])
        if outside.size and outside[-1] + 1 < len(time)
        else (0.0 if not outside.size else float(time[-1]))
    )
    return {
        "overshoot_pct": overshoot,
        "rise_time_s": rise_time,
        "settling_time_s": settling_time,
        "iae": float(np.trapezoid(error, time)),
        "control_effort": float(np.trapezoid(command**2, time)),
    }


def default_cost(signals: dict[str, np.ndarray]) -> float:
    values = metrics(signals)
    return sum(DEFAULT_COST_WEIGHTS[key] * values[key] for key in DEFAULT_COST_WEIGHTS)
