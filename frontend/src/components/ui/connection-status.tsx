"use client";

import { RefreshCw } from "lucide-react";
import { useConnection } from "@/lib/api/use-connection";

const labels = {
  connecting: "Connecting…",
  connected: "API connected",
  unavailable: "API unavailable",
  invalid: "Invalid response",
};

export function ConnectionStatus() {
  const { connection, retry } = useConnection();
  const busy = connection.state === "connecting";
  const failed = connection.state === "unavailable" || connection.state === "invalid";
  const action = failed ? "Retry API connection" : "Check API connection";

  return (
    <div className="connection flex items-center justify-end gap-2" data-state={connection.state}>
      <span role="status" className="flex items-center gap-2">
        <span className="status-dot" />
        {labels[connection.state]}
        {connection.state === "connected" && (
          <span className="font-mono text-xs text-muted">v{connection.version}</span>
        )}
        {connection.state === "unavailable" && <span className="sr-only">{connection.reason}</span>}
      </span>
      <button
        type="button"
        aria-label={action}
        title={action}
        onClick={retry}
        disabled={busy}
        className="refresh inline-flex items-center justify-center gap-1.5 rounded-md"
      >
        <RefreshCw size={15} className={busy ? "motion-safe:animate-spin" : ""} />
        {failed && "Retry"}
      </button>
    </div>
  );
}
