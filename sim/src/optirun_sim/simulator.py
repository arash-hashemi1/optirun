from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

FloatArray = NDArray[np.float64]
DT = 0.05


@dataclass(frozen=True)
class Gains:
    kp: float
    ki: float
    kd: float


@dataclass(frozen=True)
class Scenario:
    name: str
    duration: float = 30.0
    initial_speed: float = 20.0


SCENARIOS = {
    "step": Scenario("step"),
    "hill": Scenario("hill", duration=40.0),
    "stop_and_go": Scenario("stop_and_go", duration=45.0),
}
MASS_KG = 1500.0
DRAG_COEFFICIENT = 0.32
FRONTAL_AREA_M2 = 2.2
AIR_DENSITY_KG_M3 = 1.225
ROLLING_COEFFICIENT = 0.012
MAX_ACCEL_M_S2 = 3.0


def target_for(name: str, time: float) -> float:
    if name == "step":
        return 20.0 if time < 2.0 else 30.0
    if name == "hill":
        return 25.0
    if name == "stop_and_go":
        cycle = time % 15.0
        return 0.0 if 7.0 <= cycle < 10.0 else (15.0 if cycle < 7.0 else 20.0)
    raise ValueError(f"Unknown scenario: {name}")


def grade_for(name: str, time: float) -> float:
    if name == "hill" and 8.0 <= time < 24.0:
        return 0.06
    return 0.0


def simulate(gains: Gains, scenario: str | Scenario = "step") -> dict[str, FloatArray]:
    selected = (
        SCENARIOS[scenario] if isinstance(scenario, str) and scenario in SCENARIOS else scenario
    )
    if isinstance(selected, str):
        raise ValueError(f"Unknown scenario: {selected}")
    if min(gains.kp, gains.ki, gains.kd) < 0:
        raise ValueError("PID gains must be non-negative")
    time = np.arange(0.0, selected.duration + DT / 2.0, DT, dtype=np.float64)
    target = np.array([target_for(selected.name, t) for t in time], dtype=np.float64)
    speed = np.empty_like(time)
    command = np.empty_like(time)
    speed[0] = selected.initial_speed
    integral = 0.0
    previous_error = target[0] - speed[0]
    for i in range(len(time)):
        error = target[i] - speed[i]
        derivative = (error - previous_error) / DT if i else 0.0
        raw = gains.kp * error + gains.ki * integral + gains.kd * derivative
        acceleration = float(np.clip(raw, -MAX_ACCEL_M_S2, MAX_ACCEL_M_S2))
        command[i] = acceleration
        if i + 1 < len(time):
            if raw == acceleration or np.sign(error) != np.sign(raw - acceleration):
                integral += error * DT
            drag = 0.5 * AIR_DENSITY_KG_M3 * DRAG_COEFFICIENT * FRONTAL_AREA_M2 * speed[i] ** 2
            rolling = MASS_KG * 9.81 * ROLLING_COEFFICIENT * np.sign(speed[i])
            grade = MASS_KG * 9.81 * np.sin(np.arctan(grade_for(selected.name, time[i])))
            net_acceleration = acceleration - (drag + rolling + grade) / MASS_KG
            speed[i + 1] = max(0.0, speed[i] + net_acceleration * DT)
        previous_error = error
    return {"time": time, "target_speed": target, "speed": speed, "command": command}
