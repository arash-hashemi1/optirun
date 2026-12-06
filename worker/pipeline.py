from __future__ import annotations

import asyncio
import csv
import io
import json
import os
from datetime import UTC, datetime
from uuid import UUID

import numpy as np
import optuna
from azure.core.exceptions import ResourceExistsError, ResourceNotFoundError
from azure.storage.blob import BlobClient, BlobServiceClient
from optirun_sim import Gains, metrics, simulate
from optuna.trial import TrialState
from redis.asyncio import Redis
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models import Run, RunStatus, Trial
from worker.sandbox import DEFAULT_COST_SOURCE, evaluate_cost

LOG_MAXLEN = 5000
RUNS_CONTAINER = "runs"


def _blob_service(connection_string: str) -> BlobServiceClient:
    service = BlobServiceClient.from_connection_string(connection_string)
    try:
        service.create_container(RUNS_CONTAINER)
    except ResourceExistsError:
        pass
    return service


def _append_blob_log(connection_string: str, run_id: UUID, line: bytes) -> None:
    service = _blob_service(connection_string)
    append: BlobClient = service.get_blob_client(
        RUNS_CONTAINER, f"{run_id}/pipeline.log"
    )
    try:
        append.get_blob_properties()
    except ResourceNotFoundError:
        append.create_append_blob()
    append.append_block(line)
    service.close()


def _save_signals(connection_string: str, run_id: UUID, signals: dict[str, np.ndarray]) -> None:
    output = io.StringIO()
    writer = csv.writer(output)
    names = list(signals)
    writer.writerow(names)
    writer.writerows(zip(*(signals[name].tolist() for name in names), strict=True))
    service = _blob_service(connection_string)
    service.get_blob_client(RUNS_CONTAINER, f"{run_id}/best_signals.csv").upload_blob(
        output.getvalue().encode(), overwrite=True
    )
    service.close()


async def log_step(
    redis: Redis,
    connection_string: str,
    run_id: UUID,
    step: str,
    message: str,
    level: str = "INFO",
) -> None:
    entry = {
        "timestamp": datetime.now(UTC).isoformat(),
        "level": level,
        "step": step,
        "message": message,
    }
    encoded = json.dumps(entry, separators=(",", ":"))
    await redis.xadd(f"logs:{run_id}", {"data": encoded}, maxlen=LOG_MAXLEN, approximate=True)
    await asyncio.to_thread(_append_blob_log, connection_string, run_id, f"{encoded}\n".encode())


def _optuna_storage(url: str) -> optuna.storages.RDBStorage:
    return optuna.storages.RDBStorage(
        url=url,
        engine_kwargs={"connect_args": {"options": "-csearch_path=optuna"}},
    )


async def process_message(
    redis: Redis,
    message_id: str,
    fields: dict[str, str],
    sessions: async_sessionmaker[AsyncSession],
    optuna_database_url: str,
    blob_connection_string: str,
) -> None:
    run_id = UUID(fields["run_id"])
    trial: optuna.trial.Trial | None = None
    try:
        async with sessions() as session:
            run = await session.scalar(select(Run).where(Run.id == run_id))
            if run is None or run.status in {
                RunStatus.cancelled,
                RunStatus.failed,
                RunStatus.succeeded,
            }:
                await redis.xack("trials", "workers", message_id)
                return
            scenario = run.scenario
            search_space = run.search_space
            target_trials = run.n_trials
            source = run.cost_function_source or DEFAULT_COST_SOURCE
            if run.status == RunStatus.queued:
                run.status = RunStatus.running
                await session.commit()

        await log_step(redis, blob_connection_string, run_id, "prepare", "Preparing trial")
        await log_step(
            redis, blob_connection_string, run_id, "load_scenario", f"Loading {scenario} scenario"
        )
        signals = simulate(Gains(0.0, 0.0, 0.0), scenario)
        await log_step(
            redis,
            blob_connection_string,
            run_id,
            "validate_cost_function",
            "Validating cost function",
        )
        evaluate_cost(source, signals)

        storage = _optuna_storage(optuna_database_url)
        study = optuna.create_study(
            study_name=f"run-{run_id}",
            direction="minimize",
            storage=storage,
            load_if_exists=True,
        )
        trial = study.ask()
        params = {
            name: trial.suggest_float(name, float(bounds[0]), float(bounds[1]))
            for name, bounds in search_space.items()
        }
        await log_step(
            redis, blob_connection_string, run_id, "run_trials", f"Running trial {trial.number}"
        )
        signals = simulate(Gains(**params), scenario)
        metric_values = metrics(signals)
        cost = evaluate_cost(source, signals)
        study.tell(trial, cost)

        await session_record_trial(sessions, run_id, trial.number, params, cost, metric_values)
        await redis.xadd(
            f"trials:{run_id}",
            {
                "data": json.dumps(
                    {
                        "number": trial.number,
                        "params": params,
                        "cost": cost,
                        "metrics": metric_values,
                        "state": "complete",
                    }
                )
            },
        )
        completed = study.get_trials(deepcopy=False, states=(TrialState.COMPLETE,))
        is_complete = len(completed) >= target_trials
        async with sessions() as session:
            run = await session.get(Run, run_id)
            if run is not None and run.status != RunStatus.cancelled:
                run.best_cost = float(study.best_value)
                run.best_params = {key: float(value) for key, value in study.best_params.items()}
                if is_complete:
                    run.status = RunStatus.succeeded
                await session.commit()
        if is_complete:
            best = study.best_params
            best_signals = simulate(Gains(**best), scenario)
            await asyncio.to_thread(_save_signals, blob_connection_string, run_id, best_signals)
        await log_step(
            redis,
            blob_connection_string,
            run_id,
            "summarize",
            f"Trial {trial.number + 1} of {target_trials} complete; "
            f"best cost {study.best_value:.6g}",
        )
    except Exception as exc:
        if trial is not None:
            try:
                _optuna_storage(optuna_database_url).set_trial_state_values(
                    trial._trial_id, state=TrialState.FAIL
                )
            except Exception:
                pass
        async with sessions() as session:
            run = await session.get(Run, run_id)
            if run is not None and run.status not in {RunStatus.cancelled, RunStatus.succeeded}:
                run.status = RunStatus.failed
                await session.commit()
        await log_step(
            redis,
            blob_connection_string,
            run_id,
            "run_trials",
            f"Trial failed: {type(exc).__name__}: {exc}",
            "ERROR",
        )
    finally:
        await redis.xack("trials", "workers", message_id)


async def session_record_trial(
    sessions: async_sessionmaker[AsyncSession],
    run_id: UUID,
    number: int,
    params: dict[str, float],
    cost: float,
    metric_values: dict[str, float],
) -> None:
    async with sessions() as session:
        session.add(
            Trial(
                run_id=run_id,
                number=number,
                params=params,
                cost=cost,
                metrics=metric_values,
                state="complete",
            )
        )
        await session.commit()


async def process_message_if_not_cancelled(
    redis: Redis,
    message_id: str,
    fields: dict[str, str],
    sessions: async_sessionmaker[AsyncSession],
    optuna_database_url: str,
    blob_connection_string: str,
) -> None:
    if await redis.exists(f"cancel:{fields['run_id']}"):
        async with sessions() as session:
            run = await session.get(Run, UUID(fields["run_id"]))
            if run is not None and run.status == RunStatus.queued:
                run.status = RunStatus.cancelled
                await session.commit()
        await redis.xack("trials", "workers", message_id)
        return
    await process_message(
        redis, message_id, fields, sessions, optuna_database_url, blob_connection_string
    )


async def get_run(session: AsyncSession, run_id: UUID) -> Run | None:
    return await session.get(Run, run_id)


def env_optuna_database_url() -> str:
    return os.environ.get(
        "OPTUNA_DATABASE_URL",
        "postgresql+psycopg://optirun:optirun@localhost:5432/optirun",
    )


def env_blob_connection_string() -> str:
    configured = os.environ.get("AZURE_STORAGE_CONNECTION_STRING")
    if configured == "UseDevelopmentStorage=true":
        configured = None
    return configured or (
        "DefaultEndpointsProtocol=http;AccountName=devstoreaccount1;"
        "AccountKey=Eby8vdM02xNOcqFlqUwJPLlmEtlCDXJ1OUzFT50uSRZ6IFsuFq2UVErCz4I6tq/K1SZFPTOtr/KBHBeksoGMGw==;"
        "BlobEndpoint=http://azurite:10000/devstoreaccount1;"
    )
