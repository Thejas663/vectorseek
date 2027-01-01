import { useRef, useState } from "react";
import {
  ArrowUpLeft,
  ArrowRight,
  Blend,
  Columns2,
  Files,
  LoaderCircle,
  RotateCcw,
  Search,
  SlidersHorizontal,
  TextSearch,
  Waypoints,
} from "lucide-react";
import { methods, type Mode, type Status } from "@/lib/workspace/contracts";
import { defaults, type Draft } from "@/lib/workspace/options";
import { Dialog, plural } from "./shared";

const choices = { semantic: Waypoints, lexical: TextSearch, hybrid: Blend, compare: Columns2 };
const suggestions = [
  "What should I do with my bat when a delivery lands right by my toes?",
  "What should a wicketkeeper move first when collecting a delivery?",
  "How do I decide whether to run a second time?",
];
export function SearchForm({
  draft: d,
  change,
  submit,
  pending,
  compact,
  demo,
  status,
}: {
  draft: Draft;
  change: (d: Draft) => void;
  submit: (save: boolean) => void;
  pending: boolean;
  compact: boolean;
  demo: boolean;
  status: Status;
}) {
  const input = useRef<HTMLTextAreaElement>(null);
  const [save, setSave] = useState(false);
  const [settings, setSettings] = useState(false);
  const [message, setMessage] = useState("");
  const patch = (values: Partial<Draft>) => {
    setMessage("");
    change({ ...d, ...values });
  };
  const mix = d.mode === "hybrid" || d.mode === "compare";
  const hnsw = d.mode === "semantic" && d.graph;
  const invalid =
    hnsw &&
    d.breadth !== "" &&
    (!/^\d+$/.test(d.breadth) || Number(d.breadth) < 1 || Number(d.breadth) > 8192);
  function suggest(query: string) {
    patch({ query });
    input.current?.focus();
  }
  return (
    <div className={compact ? "vs-search compact" : "vs-search"}>
      {!compact && (
        <div className="vs-hero">
          <div className="vs-eyebrow">
            <Files />
            {demo ? "Cricket notes" : "Personal collection"}
            <span>·</span>
            {plural(status.documents, "document")}
          </div>
          <h1>
            <label htmlFor="question">Search your documents</label>
          </h1>
        </div>
      )}
      <form
        role="search"
        onSubmit={(event) => {
          event.preventDefault();
          if (pending) return;
          setSave(false);
          if (!d.query.trim() || Array.from(d.query).length > 4096) {
            setMessage("Enter a question or phrase up to 4,096 characters.");
            input.current?.focus();
            return;
          }
          if (invalid) {
            setMessage("Set HNSW search breadth to a whole number from 1 to 8,192.");
            return;
          }
          submit(save);
        }}
      >
        {compact && (
          <label className="sr-only" htmlFor="question">
            Search your documents
          </label>
        )}
        <div className="vs-input">
          <Search className="vs-lens" />
          <textarea
            rows={1}
            ref={input}
            id="question"
            placeholder="Ask a question or enter a phrase"
            value={d.query}
            autoComplete="off"
            spellCheck={false}
            onChange={(event) => patch({ query: event.target.value })}
            onKeyDown={(event) => {
              if (
                event.key === "Enter" &&
                !event.shiftKey &&
                !event.nativeEvent.isComposing &&
                event.keyCode !== 229
              ) {
                event.preventDefault();
                if (!event.repeat) event.currentTarget.form?.requestSubmit();
              }
            }}
          />
          <button className="vs-main" disabled={pending}>
            {pending ? (
              <>
                <LoaderCircle className="spin" />
                Searching
              </>
            ) : (
              <>
                Search
                <ArrowRight />
              </>
            )}
          </button>
        </div>
        <div className="vs-controls">
          <div role="group" className="vs-modes" aria-label="Search method">
            {(Object.keys(methods) as Mode[]).map((mode) => {
              const Icon = choices[mode];
              return (
                <button
                  type="button"
                  key={mode}
                  aria-pressed={d.mode === mode}
                  onClick={() => patch({ mode })}
                >
                  <Icon />
                  {methods[mode]}
                </button>
              );
            })}
          </div>
          <div className="vs-tools">
            <label className="vs-limit">
              Results
              <select
                aria-label="Results per method"
                value={d.limit}
                onChange={(e) => patch({ limit: Number(e.target.value) })}
              >
                {Array.from({ length: 20 }, (_, i) => (
                  <option key={i + 1}>{i + 1}</option>
                ))}
              </select>
            </label>
            <button
              type="button"
              className="vs-settings"
              onClick={() => setSettings(true)}
              aria-label="Search settings"
            >
              <SlidersHorizontal />
              {hnsw ? "HNSW" : "Settings"}
            </button>
            <label className="vs-save">
              <input
                type="checkbox"
                disabled={pending}
                checked={save}
                onChange={(e) => setSave(e.target.checked)}
              />
              Save this search
            </label>
          </div>
        </div>
        {mix && (
          <label className="vs-weight">
            Meaning weight <strong>{d.weight.toFixed(2)}</strong>
            <span>Keyword</span>
            <input
              type="range"
              aria-label="Meaning weight"
              min="0"
              max="1"
              step="0.05"
              value={d.weight}
              onChange={(e) => patch({ weight: Number(e.target.value) })}
            />
            <span>Meaning</span>
          </label>
        )}
        {message && (
          <p className="vs-alert" role="alert">
            {message}
          </p>
        )}
      </form>
      {!compact && demo && (
        <div className="vs-suggestions">
          <h2>Try a question</h2>
          {suggestions.map((q) => (
            <button key={q} onClick={() => suggest(q)}>
              {q}
              <ArrowUpLeft />
            </button>
          ))}
        </div>
      )}
      {!compact && !demo && (
        <p className="vs-hint">
          Meaning finds similar ideas. Keyword looks for the words you enter. Compare shows both
          alongside Hybrid.
        </p>
      )}
      {settings && (
        <Dialog title="Search settings" close={() => setSettings(false)}>
          <p className="vs-hint">
            Search up to 20 passages per method. Save this search stores one query and its settings
            in local plaintext history.
          </p>
          {d.mode === "semantic" ? (
            <>
              <label className="vs-check">
                <input
                  type="checkbox"
                  checked={d.graph}
                  onChange={(e) => patch({ graph: e.target.checked })}
                />
                Approximate search (HNSW)
              </label>
              <p className="vs-hint">
                Exact search is the default. Approximate search can miss close matches.
              </p>
              {hnsw && (
                <label>
                  Search breadth (ef_search)
                  <input
                    className="vs-field"
                    type="number"
                    min={1}
                    max={8192}
                    placeholder="32"
                    value={d.breadth}
                    onChange={(e) => patch({ breadth: e.target.value })}
                  />
                  <span className="vs-hint">Use a whole number from 1 to 8,192.</span>
                </label>
              )}
            </>
          ) : (
            <p className="vs-hint">Approximate search is available only in Meaning mode.</p>
          )}
          <div className="vs-actions">
            <button
              className="vs-link"
              onClick={() => {
                patch({ ...defaults, query: d.query });
                setSave(false);
              }}
            >
              <RotateCcw />
              Reset to defaults
            </button>
            <button className="vs-main" disabled={invalid} onClick={() => setSettings(false)}>
              Done
            </button>
          </div>
        </Dialog>
      )}
    </div>
  );
}
