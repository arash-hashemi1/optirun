from __future__ import annotations

import ast
import json
import subprocess
import sys
from typing import Any

import numpy as np

ALLOWED_IMPORTS = {"math", "numpy"}
FORBIDDEN_NAMES = {
    "open",
    "exec",
    "eval",
    "compile",
    "__import__",
    "globals",
    "locals",
    "getattr",
    "setattr",
}
SAFE_BUILTINS = {
    "abs": abs,
    "all": all,
    "any": any,
    "enumerate": enumerate,
    "float": float,
    "int": int,
    "len": len,
    "max": max,
    "min": min,
    "range": range,
    "round": round,
    "sum": sum,
    "zip": zip,
}
DEFAULT_COST_SOURCE = """
import numpy as np

def cost(signals):
    time = signals["time"]
    target = signals["target_speed"]
    speed = signals["speed"]
    command = signals["command"]
    iae = np.trapezoid(np.abs(target - speed), time)
    final_target = float(target[-1])
    excursion = float(np.ptp(target))
    scale = max(excursion, 1e-9) if excursion else max(abs(final_target), 1e-9)
    overshoot = max(0.0, (float(np.max(speed)) - final_target) / scale * 100.0)
    effort = np.trapezoid(command ** 2, time)
    return float(iae + 0.2 * overshoot + 0.05 * effort)
""".strip()


class SandboxError(ValueError):
    pass


class SandboxTimeout(SandboxError):
    pass


def validate_source(source: str) -> None:
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        raise SandboxError(f"Invalid Python: {exc.msg}") from exc
    if not any(
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == "cost"
        for node in tree.body
    ):
        raise SandboxError("Cost function must define cost(signals)")
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and any(
            alias.name not in ALLOWED_IMPORTS for alias in node.names
        ):
            raise SandboxError("Only math and numpy imports are allowed")
        if isinstance(node, ast.ImportFrom) and node.module not in ALLOWED_IMPORTS:
            raise SandboxError("Only math and numpy imports are allowed")
        if isinstance(node, ast.Name) and (node.id in FORBIDDEN_NAMES or node.id.startswith("__")):
            raise SandboxError(f"Forbidden name: {node.id}")
        if isinstance(node, ast.Attribute) and (
            node.attr.startswith("__")
            or node.attr in {"load", "save", "loadtxt", "savetxt", "fromfile", "memmap"}
        ):
            raise SandboxError(f"Forbidden attribute: {node.attr}")


_RUNNER = r"""import json, math, sys
import numpy as np

def safe_import(name, globals=None, locals=None, fromlist=(), level=0):
    if name not in {"math", "numpy"}:
        raise ImportError("only math and numpy are allowed")
    return __import__(name, globals, locals, fromlist, level)

payload = json.loads(sys.stdin.read())
safe_builtins = {
    "abs": abs, "all": all, "any": any, "enumerate": enumerate,
    "float": float, "int": int, "len": len, "max": max, "min": min,
    "range": range, "round": round, "sum": sum, "zip": zip,
    "__import__": safe_import,
}
namespace = {
    "__builtins__": safe_builtins,
    "math": math,
    "np": np,
    "numpy": np,
}
exec(compile(payload["source"], "<cost-function>", "exec"), namespace, namespace)
signals = {name: np.asarray(values, dtype=float) for name, values in payload["signals"].items()}
value = float(namespace["cost"](signals))
if not math.isfinite(value):
    raise ValueError("cost must be finite")
print(json.dumps(value))
"""


def evaluate_cost(source: str, signals: dict[str, np.ndarray], timeout: float = 2.0) -> float:
    validate_source(source)
    payload: dict[str, Any] = {
        "source": source,
        "signals": {name: values.tolist() for name, values in signals.items()},
    }
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-c", _RUNNER],
            input=json.dumps(payload),
            text=True,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise SandboxTimeout(f"Cost function exceeded {timeout:g} seconds") from exc
    if result.returncode != 0:
        raise SandboxError(result.stderr.strip() or "Cost function failed")
    try:
        return float(json.loads(result.stdout))
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        raise SandboxError("Cost function did not return a number") from exc
