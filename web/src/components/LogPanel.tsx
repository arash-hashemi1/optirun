import { useEffect, useState } from "react";
import { connectRunEvents } from "../api/client";

type LogEntry = {
  timestamp?: string;
  level?: string;
  step?: string;
  message?: string;
};
type Props = { token: string; runId: string; onTrial?: () => void };

export function LogPanel({ token, runId, onTrial }: Props) {
  const [logs, setLogs] = useState<LogEntry[]>([]);
  useEffect(() => {
    const controller = new AbortController();
    connectRunEvents(
      token,
      runId,
      (type, data) => {
        if (type === "log")
          setLogs((items) => [...items.slice(-199), data as LogEntry]);
        if (type === "trial") onTrial?.();
      },
      controller.signal,
    );
    return () => controller.abort();
  }, [token, runId, onTrial]);
  return (
    <section className="card log-card">
      <div className="section-heading">
        <div>
          <span className="eyebrow">LIVE STREAM</span>
          <h3>Pipeline log</h3>
        </div>
        <span className="live-dot">Live</span>
      </div>
      <div className="log-list" aria-live="polite">
        {logs.length === 0 ? (
          <p className="muted">Waiting for the first pipeline step…</p>
        ) : (
          logs.map((entry, index) => (
            <article className="log-entry" key={`${entry.timestamp}-${index}`}>
              <span className="step-badge">{entry.step ?? "event"}</span>
              <span className="log-message">
                {entry.message ?? JSON.stringify(entry)}
              </span>
              <time>{entry.level ?? "INFO"}</time>
            </article>
          ))
        )}
      </div>
    </section>
  );
}
