import { useState } from "react";
import { History as Clock, Play, Trash2 } from "lucide-react";
import { call, problem, type Problem } from "@/lib/workspace/client";
import { historySchema, methods, removed, type Entry } from "@/lib/workspace/contracts";
import { Dialog, Failure, limit, Pager, useRead } from "./shared";

export function History({
  epoch,
  replay,
  revision,
}: {
  epoch: number;
  replay: (entry: Entry) => void;
  revision: number;
}) {
  const [offset, setOffset] = useState(0);
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<Problem>();
  const { data, error, retry } = useRead(
    "history?limit=" + limit + "&offset=" + offset,
    historySchema,
    epoch,
  );
  async function remove(id?: number) {
    if (busy) return;
    setBusy(true);
    setFailure(undefined);
    try {
      await call(id ? "history/" + id : "history", removed, { method: "DELETE" });
      if (!id) setOffset(0);
      else if (data?.items.length === 1 && offset) setOffset(offset - limit);
    } catch (e) {
      setFailure(problem(e));
    } finally {
      setConfirm(false);
      setBusy(false);
      retry();
    }
  }
  return (
    <section className="vs-library">
      <div className="vs-between">
        <h1>History</h1>
        {!!data?.total && (
          <button className="vs-btn" disabled={busy} onClick={() => setConfirm(true)}>
            <Trash2 />
            Clear history
          </button>
        )}
      </div>
      <p className="vs-hint">
        Only searches you choose to save appear here. The latest 50 are stored locally in plaintext.
        Deleting documents leaves these queries in history.
      </p>
      {failure && <Failure error={failure} />}
      {error ? (
        <Failure error={error} retry={retry} />
      ) : !data ? (
        <p>Loading history…</p>
      ) : !data.total ? (
        <div className="vs-zero">
          <Clock />
          <h3>No saved searches</h3>
          <p>Choose “Save this search” before submitting a question.</p>
        </div>
      ) : (
        <div className="vs-items">
          {data.items.map((entry) => (
            <div className="vs-item" key={entry.id}>
              <Clock />
              <span>
                <strong>{entry.request.query}</strong>
                <small>
                  {methods[entry.request.mode]} · {new Date(entry.created_at).toLocaleString()} ·
                  Revision {entry.collection_revision}
                  {entry.collection_revision !== revision ? " · Sources changed" : ""}
                </small>
              </span>
              <button className="vs-link" disabled={busy} onClick={() => replay(entry)}>
                <Play />
                Rerun
              </button>
              <button
                className="vs-icon"
                disabled={busy}
                aria-label="Remove saved search"
                onClick={() => remove(entry.id)}
              >
                <Trash2 />
              </button>
            </div>
          ))}
          <Pager offset={offset} change={setOffset} total={data.total} />
        </div>
      )}
      {confirm && (
        <Dialog title="Clear all saved searches?" busy={busy} close={() => setConfirm(false)}>
          <p>Your documents will stay in this collection. This removes all saved queries.</p>
          <div className="vs-actions">
            <button className="vs-link" disabled={busy} onClick={() => setConfirm(false)}>
              Cancel
            </button>
            <button className="vs-main" disabled={busy} onClick={() => remove()}>
              Confirm clear
            </button>
          </div>
        </Dialog>
      )}
    </section>
  );
}
