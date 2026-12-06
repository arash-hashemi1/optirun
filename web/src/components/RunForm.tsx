import { useState, type FormEvent } from "react";
import { draftCost } from "../api/client";
import type { RunInput, CostDraft } from "../api/client";

type Props = {
  token: string;
  onSubmit: (input: RunInput) => Promise<void>;
  onCancel: () => void;
};

type Values = {
  name: string;
  scenario: string;
  kp: string;
  ki: string;
  kd: string;
  trials: string;
};
const initial: Values = {
  name: "",
  scenario: "step",
  kp: "0.01, 2",
  ki: "0, 0.5",
  kd: "0, 0.5",
  trials: "30",
};

export function validateRunForm(values: Values): string | null {
  if (!values.name.trim()) return "Give this run a name.";
  const trials = Number(values.trials);
  if (!Number.isInteger(trials) || trials < 1 || trials > 10000) {
    return "Trials must be a whole number from 1 to 10,000.";
  }
  for (const [label, range] of [
    ["Kp", values.kp],
    ["Ki", values.ki],
    ["Kd", values.kd],
  ] as const) {
    const [low, high, extra] = range.split(",").map(Number);
    if (
      extra !== undefined ||
      !Number.isFinite(low) ||
      !Number.isFinite(high) ||
      low < 0 ||
      low >= high
    ) {
      return `${label} needs two increasing, non-negative values.`;
    }
  }
  return null;
}

export function RunForm({ token, onSubmit, onCancel }: Props) {
  const [values, setValues] = useState(initial);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [goal, setGoal] = useState("");
  const [draft, setDraft] = useState<CostDraft | null>(null);
  const [draftError, setDraftError] = useState("");
  const [customCode, setCustomCode] = useState("");
  const [costMode, setCostMode] = useState<"default" | "custom">("default");
  const [generated, setGenerated] = useState(false);

  const update = (key: keyof Values, value: string) =>
    setValues((previous) => ({ ...previous, [key]: value }));

  const askAgent = async () => {
    setDraftError("");
    try {
      setDraft(await draftCost(token, goal, values.scenario));
    } catch (cause) {
      setDraftError(
        cause instanceof Error
          ? cause.message
          : "Could not draft a cost function.",
      );
    }
  };

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const validation = validateRunForm(values);
    if (validation) {
      setError(validation);
      return;
    }
    if (costMode === "custom" && !customCode.trim()) {
      setError("Add a Python cost function or ask the agent to draft one.");
      return;
    }
    setError("");
    setBusy(true);
    const bounds = (text: string) =>
      text.split(",").map((part) => Number(part.trim()));
    try {
      await onSubmit({
        name: values.name.trim(),
        scenario: values.scenario as RunInput["scenario"],
        search_space: {
          kp: bounds(values.kp),
          ki: bounds(values.ki),
          kd: bounds(values.kd),
        },
        n_trials: Number(values.trials),
        cost_function_source: customCode || null,
        generated_by_agent: generated,
      });
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "Could not create run.",
      );
      setBusy(false);
    }
  };

  return (
    <form className="card form-card" onSubmit={submit} noValidate>
      <div className="section-heading">
        <div>
          <span className="eyebrow">NEW EXPERIMENT</span>
          <h2>Set the search space</h2>
        </div>
        <button
          type="button"
          className="icon-button"
          aria-label="Close form"
          onClick={onCancel}
        >
          ×
        </button>
      </div>
      <label>
        Run name
        <input
          value={values.name}
          onChange={(event) => update("name", event.target.value)}
          placeholder="e.g. Smooth hill climb"
        />
      </label>
      <div className="field-grid two">
        <label>
          Scenario
          <select
            value={values.scenario}
            onChange={(event) => update("scenario", event.target.value)}
          >
            <option value="step">Step response</option>
            <option value="hill">Hill climb</option>
            <option value="stop_and_go">Stop and go</option>
          </select>
        </label>
        <label>
          Trials
          <input
            type="number"
            min="1"
            max="10000"
            value={values.trials}
            onChange={(event) => update("trials", event.target.value)}
          />
        </label>
      </div>
      <div className="field-grid three">
        {(["kp", "ki", "kd"] as const).map((gain) => (
          <label key={gain}>
            {gain.toUpperCase()} range
            <input
              value={values[gain]}
              onChange={(event) => update(gain, event.target.value)}
              aria-label={`${gain.toUpperCase()} range`}
            />
            <small>low, high</small>
          </label>
        ))}
      </div>
      <label>
        Cost function
        <select
          value={costMode}
          onChange={(event) => {
            const mode = event.target.value as "default" | "custom";
            setCostMode(mode);
            if (mode === "default") {
              setCustomCode("");
              setGenerated(false);
            }
          }}
        >
          <option value="default">Default weighted score</option>
          <option value="custom">Custom Python function</option>
        </select>
      </label>
      {costMode === "custom" && (
        <label>
          Python cost function
          <textarea
            value={customCode}
            onChange={(event) => setCustomCode(event.target.value)}
            rows={7}
            spellCheck={false}
          />
        </label>
      )}
      <div className="agent-draft">
        <div>
          <strong>Need a custom objective?</strong>
          <p>
            Describe what matters and let the local agent draft a cost function.
          </p>
        </div>
        <label>
          Goal
          <input
            value={goal}
            onChange={(event) => setGoal(event.target.value)}
            placeholder="Minimize overshoot while keeping control smooth"
          />
        </label>
        <button
          type="button"
          className="button secondary"
          onClick={askAgent}
          disabled={!goal.trim()}
        >
          Draft with agent
        </button>
        {draftError && (
          <p role="alert" className="error-text">
            {draftError}
          </p>
        )}
        {draft && (
          <div className="draft-preview">
            <div>
              <strong>Agent draft</strong>
              <p>{draft.explanation}</p>
              <small>Sources: {draft.cited_sections.join(", ")}</small>
            </div>
            <pre>{draft.code}</pre>
            <button
              type="button"
              className="button secondary"
              onClick={() => {
                setCustomCode(draft.code);
                setCostMode("custom");
                setGenerated(true);
              }}
            >
              Approve and insert
            </button>
          </div>
        )}
      </div>
      {error && (
        <p role="alert" className="error-text">
          {error}
        </p>
      )}
      <div className="form-actions">
        <button type="button" className="button quiet" onClick={onCancel}>
          Back
        </button>
        <button className="button primary" disabled={busy}>
          {busy ? "Creating…" : "Start optimization"}
        </button>
      </div>
    </form>
  );
}
