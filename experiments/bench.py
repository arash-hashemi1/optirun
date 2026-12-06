from __future__ import annotations

import os
import platform
import subprocess
import time
from datetime import date
from pathlib import Path

import httpx

API_URL = os.environ.get("API_URL", "http://localhost:8000")
OUTPUT = Path(__file__).resolve().parents[1] / "docs" / "bench.md"


def scale_workers(count: int) -> None:
    subprocess.run(
        ["docker", "compose", "up", "-d", "--build", "--scale", f"worker={count}"],
        check=True,
    )


def run_benchmark(client: httpx.Client, headers: dict[str, str]) -> tuple[int, float]:
    started = time.perf_counter()
    response = client.post(
        f"{API_URL}/api/v1/runs",
        headers=headers,
        json={
            "name": "phase-2-benchmark",
            "scenario": "step",
            "search_space": {"kp": [0.01, 2.0], "ki": [0.0, 0.5], "kd": [0.0, 0.5]},
            "n_trials": 50,
        },
    )
    response.raise_for_status()
    run_id = response.json()["id"]
    while True:
        current = client.get(f"{API_URL}/api/v1/runs/{run_id}", headers=headers)
        current.raise_for_status()
        status = current.json()["status"]
        if status in {"succeeded", "failed", "cancelled"}:
            duration = time.perf_counter() - started
            if status != "succeeded":
                raise RuntimeError(f"Benchmark run {run_id} ended as {status}")
            return 50, duration
        time.sleep(0.5)


def main() -> None:
    results: list[tuple[int, float]] = []
    try:
        with httpx.Client(timeout=30.0) as client:
            login = client.post(
                f"{API_URL}/api/v1/auth/dev-login", json={"username": "benchmark"}
            )
            login.raise_for_status()
            headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
            for workers in (1, 4):
                scale_workers(workers)
                trials, seconds = run_benchmark(client, headers)
                results.append((workers, seconds))
                print(f"{trials} trials, {workers} worker(s): {seconds:.2f} s")
    finally:
        scale_workers(1)

    machine = platform.platform()
    processor = platform.processor() or "unknown"
    cpu_count = os.cpu_count() or 1
    report = [
        "# Phase 2 benchmark",
        "",
        f"Date: {date.today().isoformat()}",
        f"Machine: {machine}; processor: {processor}; logical CPUs: {cpu_count}",
        "",
        "Command: `make bench` (50-trial run for each worker count)",
        "",
        "| Workers | Trials | Wall-clock duration (s) |",
        "|---:|---:|---:|",
    ]
    report.extend(f"| {workers} | 50 | {seconds:.2f} |" for workers, seconds in results)
    OUTPUT.write_text("\n".join(report) + "\n")


if __name__ == "__main__":
    main()
