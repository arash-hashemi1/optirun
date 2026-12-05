# OptiRun simulator

## Vehicle model

The longitudinal model updates at a fixed 0.05 second step. It combines commanded acceleration with aerodynamic drag, rolling resistance, and road grade. The vehicle has a 1,500 kg mass, a 0.32 drag coefficient, a 2.2 m² frontal area, and a 0.012 rolling resistance coefficient.

## Controller

A discrete PID controller tracks target speed. Its acceleration command is saturated to -3 through 3 m/s². The integral term uses conditional integration to limit windup while saturated.

## Signals

- `time`: elapsed time, seconds.
- `target_speed`: desired vehicle speed, metres per second.
- `speed`: simulated vehicle speed, metres per second.
- `command`: saturated acceleration command, metres per second squared.

## Scenarios

- `step`: speed target changes from 20 to 30 m/s after 2 seconds.
- `hill`: target is 25 m/s and a 6% grade applies from 8 to 24 seconds.
- `stop_and_go`: target speed cycles through 15 m/s, 0 m/s, and 20 m/s.

## Metrics

Overshoot is the peak speed above the final target divided by the target step, in percent. Rise time is the time to reach 90% of the target step. Settling time is the last entry into a 2% band around the final target. IAE is the time integral of absolute speed error (m·s). Control effort is the time integral of squared commanded acceleration ((m/s²)²·s).

## Cost function

The default cost is `1.0 * IAE + 0.2 * overshoot_pct + 0.05 * control_effort`; weights live in `DEFAULT_COST_WEIGHTS` in the shared simulator package.

Custom cost functions use this contract:

```python
def cost(signals: dict[str, np.ndarray]) -> float: ...
```
