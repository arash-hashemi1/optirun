import type { Run } from "../api/client";

export function RunActions({
  run,
  onEdit,
  onCancel,
}: {
  run: Run;
  onEdit: () => void;
  onCancel: () => void;
}) {
  const queued = run.status === "queued";
  const active = queued || run.status === "running";
  if (!active) return null;
  return (
    <div className="run-actions">
      {queued && (
        <button className="button secondary" onClick={onEdit}>
          Edit run
        </button>
      )}
      <button className="button danger" onClick={onCancel}>
        Cancel run
      </button>
    </div>
  );
}
