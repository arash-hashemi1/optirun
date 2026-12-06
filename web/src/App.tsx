import { useState } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { login } from "./api/client";
import { useRunActions, useRuns, useTrials } from "./api/queries";
import type { Run, RunInput } from "./api/client";
import { RunActions } from "./components/RunActions";
import { RunDetail } from "./components/RunDetail";
import { RunForm } from "./components/RunForm";

const queryClient = new QueryClient({
  defaultOptions: { queries: { staleTime: 2000, retry: 1 } },
});

function LoginScreen({
  onLogin,
}: {
  onLogin: (token: string, username: string) => void;
}) {
  const [username, setUsername] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!/^[a-zA-Z0-9_.-]{1,128}$/.test(username)) {
      setError("Use 1–128 letters, numbers, dots, dashes or underscores.");
      return;
    }
    setBusy(true);
    try {
      onLogin(await login(username), username);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not sign in.");
      setBusy(false);
    }
  };
  return (
    <main className="login-shell">
      <div className="login-brand">
        <span className="brand-mark">O</span>
        <span>OptiRun</span>
      </div>
      <section className="login-card">
        <span className="eyebrow">CONTROL, OPTIMIZED</span>
        <h1>Find the calm in the curve.</h1>
        <p>
          Run PID tuning experiments against a vehicle model, then watch every
          trial land in real time.
        </p>
        <form onSubmit={(event) => void submit(event)}>
          <label htmlFor="username">Developer username</label>
          <input
            id="username"
            autoComplete="username"
            value={username}
            onChange={(event) => setUsername(event.target.value)}
            placeholder="e.g. alex"
          />
          {error && (
            <p role="alert" className="error-text">
              {error}
            </p>
          )}
          <button className="button primary full-width" disabled={busy}>
            {busy ? "Signing in…" : "Continue"}
          </button>
        </form>
        <small>Local demo sign-in · no external account required</small>
      </section>
      <div className="login-orbit orbit-one" />
      <div className="login-orbit orbit-two" />
    </main>
  );
}

function RunRow({
  run,
  token,
  onOpen,
  onChanged,
}: {
  run: Run;
  token: string;
  onOpen: () => void;
  onChanged: () => void;
}) {
  const trials = useTrials(token, run.id);
  const actions = useRunActions(token);
  const cancel = async () => {
    await actions.cancel.mutateAsync(run.id);
    onChanged();
  };
  const completed = trials.data?.length ?? 0;
  const percent = Math.min(100, Math.round((completed / run.n_trials) * 100));
  return (
    <article className="run-row">
      <button className="run-row-open" onClick={onOpen}>
        <div className="run-icon">
          {run.scenario === "hill"
            ? "↗"
            : run.scenario === "stop_and_go"
              ? "⇄"
              : "⌁"}
        </div>
        <div className="run-main">
          <div className="run-name-line">
            <strong>{run.name}</strong>
            <span className={`status-pill ${run.status}`}>{run.status}</span>
          </div>
          <span className="run-meta">
            {run.scenario.replaceAll("_", " ")} ·{" "}
            {new Date(run.created_at).toLocaleDateString()}
          </span>
          <div className="row-progress">
            <span>
              <i style={{ width: `${percent}%` }} />
            </span>
            <small>
              {completed}/{run.n_trials}
            </small>
          </div>
        </div>
        <div className="run-cost">
          <span>BEST COST</span>
          <strong>{run.best_cost?.toFixed(3) ?? "—"}</strong>
        </div>
      </button>
      <RunActions run={run} onEdit={onOpen} onCancel={() => void cancel()} />
    </article>
  );
}

function RunsPage({
  token,
  onOpen,
  onNew,
}: {
  token: string;
  onOpen: (id: string) => void;
  onNew: () => void;
}) {
  const runs = useRuns(token);
  const actions = useRunActions(token);
  return (
    <div className="runs-page">
      <div className="welcome-row">
        <div>
          <span className="eyebrow">YOUR WORKSPACE</span>
          <h1>Optimization runs</h1>
          <p>Explore the search. Keep the gains that move you forward.</p>
        </div>
        <button className="button primary" onClick={onNew}>
          <span>＋</span> New run
        </button>
      </div>
      {runs.isPending ? (
        <div className="card loading-card">Loading your runs…</div>
      ) : runs.isError ? (
        <div className="card error-card" role="alert">
          {runs.error.message}
        </div>
      ) : runs.data.length === 0 ? (
        <section className="card empty-card">
          <div className="empty-art">⌁</div>
          <h2>Every great controller starts somewhere.</h2>
          <p>
            Create your first run and let Optuna search for a better set of
            gains.
          </p>
          <button className="button primary" onClick={onNew}>
            Create a run
          </button>
        </section>
      ) : (
        <section className="card runs-card">
          <div className="runs-card-heading">
            <div>
              <h2>Recent runs</h2>
              <span>
                {runs.data.length} experiment{runs.data.length === 1 ? "" : "s"}
              </span>
            </div>
            <button
              className="button secondary compact"
              onClick={() =>
                void queryClient.invalidateQueries({ queryKey: ["runs"] })
              }
            >
              Refresh
            </button>
          </div>
          {runs.data.map((run) => (
            <RunRow
              key={run.id}
              run={run}
              token={token}
              onOpen={() => onOpen(run.id)}
              onChanged={() =>
                void queryClient.invalidateQueries({ queryKey: ["runs"] })
              }
            />
          ))}
          {actions.create.isError && (
            <p className="error-text">{actions.create.error.message}</p>
          )}
        </section>
      )}
    </div>
  );
}

function Dashboard({
  token,
  onLogout,
}: {
  token: string;
  onLogout: () => void;
}) {
  const [runId, setRunId] = useState("");
  const [creating, setCreating] = useState(false);
  const actions = useRunActions(token);
  const create = async (input: RunInput) => {
    const run = await actions.create.mutateAsync(input);
    await queryClient.invalidateQueries({ queryKey: ["runs"] });
    setCreating(false);
    setRunId(run.id);
  };
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="brand-mark">O</span>
          <span>OptiRun</span>
        </div>
        <div className="workspace-label">WORKSPACE</div>
        <button
          className={`nav-item ${!runId && !creating ? "selected" : ""}`}
          onClick={() => {
            setRunId("");
            setCreating(false);
          }}
        >
          <span className="nav-symbol">▦</span>Runs
        </button>
        <button
          className="nav-item"
          onClick={() => {
            setRunId("");
            setCreating(true);
          }}
        >
          <span className="nav-symbol">＋</span>New experiment
        </button>
        <div className="sidebar-bottom">
          <div className="avatar">
            {(sessionStorage.getItem("optirun.username") ?? "U")
              .slice(0, 1)
              .toUpperCase()}
          </div>
          <div className="profile-text">
            <strong>
              {sessionStorage.getItem("optirun.username") ?? "Signed in"}
            </strong>
            <span>Developer workspace</span>
          </div>
          <button className="signout" aria-label="Sign out" onClick={onLogout}>
            ↗
          </button>
        </div>
      </aside>
      <main className="content-area">
        {creating ? (
          <RunForm
            token={token}
            onSubmit={create}
            onCancel={() => setCreating(false)}
          />
        ) : runId ? (
          <RunDetail token={token} runId={runId} onBack={() => setRunId("")} />
        ) : (
          <RunsPage
            token={token}
            onOpen={setRunId}
            onNew={() => setCreating(true)}
          />
        )}
      </main>
    </div>
  );
}

export default function App() {
  const [token, setToken] = useState(
    () => sessionStorage.getItem("optirun.token") ?? "",
  );
  const saveToken = (value: string, username: string) => {
    sessionStorage.setItem("optirun.token", value);
    sessionStorage.setItem("optirun.username", username);
    setToken(value);
    void queryClient.invalidateQueries();
  };
  const logout = () => {
    sessionStorage.removeItem("optirun.token");
    sessionStorage.removeItem("optirun.username");
    setToken("");
    queryClient.clear();
  };
  return (
    <QueryClientProvider client={queryClient}>
      {token ? (
        <Dashboard token={token} onLogout={logout} />
      ) : (
        <LoginScreen onLogin={saveToken} />
      )}
    </QueryClientProvider>
  );
}
