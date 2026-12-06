import { useCallback, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  useBestSignals,
  useRun,
  useRunActions,
  useTrials,
} from "../api/queries";
import type { Trial } from "../api/client";
import { LogPanel } from "./LogPanel";
import { RunActions } from "./RunActions";

function CostChart({ trials }: { trials: Trial[] }) {
  const points = trials.reduce<{ trial: number; cost: number; best: number }[]>(
    (items, trial) => {
      if (trial.cost !== null) {
        const best = Math.min(
          items.at(-1)?.best ?? Number.POSITIVE_INFINITY,
          trial.cost,
        );
        items.push({ trial: trial.number + 1, cost: trial.cost, best });
      }
      return items;
    },
    [],
  );
  return (
    <div className="chart-wrap">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart
          data={points}
          margin={{ left: -18, right: 12, top: 12, bottom: 4 }}
        >
          <CartesianGrid strokeDasharray="3 3" stroke="#edf0f5" />
          <XAxis dataKey="trial" tickLine={false} axisLine={false} />
          <YAxis tickLine={false} axisLine={false} />
          <Tooltip />
          <Legend />
          <Line
            type="monotone"
            dataKey="cost"
            stroke="#7e8ca5"
            dot={false}
            name="Trial cost"
          />
          <Line
            type="monotone"
            dataKey="best"
            stroke="#5368d8"
            strokeWidth={2.5}
            dot={false}
            name="Best so far"
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

function SignalCharts({ signals }: { signals: Record<string, number[]> }) {
  const times = signals.time ?? [];
  const speedData = times.map((time, index) => ({
    time,
    target: signals.target_speed?.[index],
    speed: signals.speed?.[index],
  }));
  const commandData = times.map((time, index) => ({
    time,
    command: signals.command?.[index],
  }));
  return (
    <div className="chart-grid">
      <section className="card chart-card">
        <div className="section-heading">
          <div>
            <span className="eyebrow">BEST TRIAL</span>
            <h3>Target vs actual speed</h3>
          </div>
          <span className="unit">m/s</span>
        </div>
        <div className="chart-wrap">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={speedData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#edf0f5" />
              <XAxis dataKey="time" tickLine={false} axisLine={false} />
              <YAxis tickLine={false} axisLine={false} />
              <Tooltip />
              <Legend />
              <Line
                type="monotone"
                dataKey="target"
                stroke="#7e8ca5"
                dot={false}
                name="Target"
              />
              <Line
                type="monotone"
                dataKey="speed"
                stroke="#5368d8"
                strokeWidth={2.5}
                dot={false}
                name="Actual"
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </section>
      <section className="card chart-card">
        <div className="section-heading">
          <div>
            <span className="eyebrow">BEST TRIAL</span>
            <h3>Control command</h3>
          </div>
          <span className="unit">m/s²</span>
        </div>
        <div className="chart-wrap">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={commandData}>
              <CartesianGrid strokeDasharray="3 3" stroke="#edf0f5" />
              <XAxis dataKey="time" tickLine={false} axisLine={false} />
              <YAxis tickLine={false} axisLine={false} />
              <Tooltip />
              <Line
                type="monotone"
                dataKey="command"
                stroke="#2a9d8f"
                strokeWidth={2.5}
                dot={false}
                name="Command"
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </section>
    </div>
  );
}

function TrialTable({ trials }: { trials: Trial[] }) {
  return (
    <section className="card table-card">
      <div className="section-heading">
        <div>
          <span className="eyebrow">SEARCH HISTORY</span>
          <h3>Trials</h3>
        </div>
        <span className="count-chip">{trials.length} trials</span>
      </div>
      <div className="table-scroll">
        <table>
          <thead>
            <tr>
              <th>Trial</th>
              <th>State</th>
              <th>Cost</th>
              <th>Kp</th>
              <th>Ki</th>
              <th>Kd</th>
            </tr>
          </thead>
          <tbody>
            {trials.map((trial) => (
              <tr key={trial.id}>
                <td>#{trial.number + 1}</td>
                <td>
                  <span className={`state-dot ${trial.state}`}>
                    {trial.state}
                  </span>
                </td>
                <td>{trial.cost?.toFixed(3) ?? "—"}</td>
                <td>{trial.params.kp?.toFixed(3) ?? "—"}</td>
                <td>{trial.params.ki?.toFixed(3) ?? "—"}</td>
                <td>{trial.params.kd?.toFixed(3) ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {trials.length === 0 && (
          <p className="empty-inline">
            Trials will appear as the worker completes them.
          </p>
        )}
      </div>
    </section>
  );
}

export function RunDetail({
  token,
  runId,
  onBack,
}: {
  token: string;
  runId: string;
  onBack: () => void;
}) {
  const queryClient = useQueryClient();
  const runQuery = useRun(token, runId);
  const trialsQuery = useTrials(token, runId);
  const run = runQuery.data;
  const trials = trialsQuery.data ?? [];
  const signalQuery = useBestSignals(token, runId, run?.status === "succeeded");
  const actions = useRunActions(token);
  const [editing, setEditing] = useState(false);
  const [editName, setEditName] = useState("");
  const [actionError, setActionError] = useState("");
  const refreshTrials = useCallback(() => {
    void queryClient.invalidateQueries({ queryKey: ["runs", runId, "trials"] });
    void queryClient.invalidateQueries({ queryKey: ["runs", runId] });
  }, [queryClient, runId]);

  if (runQuery.isPending)
    return <div className="card loading-card">Loading run…</div>;
  if (runQuery.isError || !run)
    return (
      <div className="card error-card" role="alert">
        {runQuery.error?.message ?? "Run not found."}
        <button className="button quiet" onClick={onBack}>
          Back to runs
        </button>
      </div>
    );

  const cancel = async () => {
    setActionError("");
    try {
      await actions.cancel.mutateAsync(run.id);
    } catch (cause) {
      setActionError(
        cause instanceof Error ? cause.message : "Could not cancel run.",
      );
    }
  };
  const saveEdit = async () => {
    setActionError("");
    try {
      await actions.patch.mutateAsync({
        id: run.id,
        name: editName || run.name,
        n_trials: run.n_trials,
      });
      setEditing(false);
    } catch (cause) {
      setActionError(
        cause instanceof Error ? cause.message : "Could not update run.",
      );
    }
  };
  const progress = Math.min(
    100,
    Math.round((trials.length / run.n_trials) * 100),
  );
  return (
    <div className="detail-view">
      <button className="back-link" onClick={onBack}>
        ← All runs
      </button>
      <section className="detail-hero">
        <div>
          <div className="title-line">
            <span className={`status-pill ${run.status}`}>{run.status}</span>
            <span className="scenario-label">
              {run.scenario.replaceAll("_", " ")}
            </span>
          </div>
          <h1>{run.name}</h1>
          <p>
            Run ID <code>{run.id.slice(0, 8)}</code> · created{" "}
            {new Date(run.created_at).toLocaleString()}
          </p>
        </div>
        <RunActions
          run={run}
          onEdit={() => {
            setEditName(run.name);
            setEditing(true);
          }}
          onCancel={() => void cancel()}
        />
      </section>
      {editing && (
        <section className="card edit-card">
          <label>
            Run name
            <input
              value={editName}
              onChange={(event) => setEditName(event.target.value)}
            />
          </label>
          <div className="form-actions">
            <button className="button quiet" onClick={() => setEditing(false)}>
              Discard
            </button>
            <button className="button primary" onClick={() => void saveEdit()}>
              Save changes
            </button>
          </div>
        </section>
      )}
      {actionError && (
        <p role="alert" className="error-text">
          {actionError}
        </p>
      )}
      <div className="summary-grid">
        <div className="card summary-card">
          <span>Progress</span>
          <strong>
            {trials.length}
            <small> / {run.n_trials}</small>
          </strong>
          <div className="progress-track">
            <i style={{ width: `${progress}%` }} />
          </div>
        </div>
        <div className="card summary-card">
          <span>Best cost</span>
          <strong>{run.best_cost?.toFixed(3) ?? "—"}</strong>
          <small>
            {run.best_params
              ? `Kp ${run.best_params.kp.toFixed(2)} · Ki ${run.best_params.ki.toFixed(2)} · Kd ${run.best_params.kd.toFixed(2)}`
              : "Awaiting first completed trial"}
          </small>
        </div>
        <div className="card summary-card">
          <span>Search space</span>
          <strong className="gain-values">
            Kp {run.search_space.kp?.join("–")}
            <br />
            Ki {run.search_space.ki?.join("–")}
            <br />
            Kd {run.search_space.kd?.join("–")}
          </strong>
          <small>PID gain ranges</small>
        </div>
      </div>
      <section className="card chart-card">
        <div className="section-heading">
          <div>
            <span className="eyebrow">OPTIMIZATION</span>
            <h3>Cost convergence</h3>
          </div>
          <span className="unit">lower is better</span>
        </div>
        <CostChart trials={trials} />
      </section>
      {run.status === "succeeded" && signalQuery.data && (
        <SignalCharts signals={signalQuery.data.signals} />
      )}
      <div className="detail-columns">
        <TrialTable trials={trials} />
        <LogPanel token={token} runId={run.id} onTrial={refreshTrials} />
      </div>
    </div>
  );
}
