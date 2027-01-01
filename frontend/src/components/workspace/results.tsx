import { useState, useSyncExternalStore, useEffect, useRef } from "react";
import { ChevronRight, FileText, SearchX, Map as MapIcon } from "lucide-react";
import { methods, rankings, type Ranking, type Results } from "@/lib/workspace/contracts";
import { units, details, findHit } from "@/lib/workspace/scores";
import { Explanation } from "./explanation";
import { PassageMap, useProjection } from "./passage-map";
import { Dialog, sourceName } from "./shared";
import { Reader } from "./reader";

const small = () => window.matchMedia("(max-width: 919px)");
function subscribe(fn: () => void) {
  const media = small();
  media.addEventListener("change", fn);
  return () => media.removeEventListener("change", fn);
}
export type Pin = { chosen?: string; view: Ranking; why: boolean };
export type Previous = { pin: Pin; data: Results };
export function ResultList({
  results: r,
  refresh,
  query,
  prior,
  remember,
  invalidate,
}: {
  results: Results;
  refresh: () => void;
  query: string;
  prior?: Previous;
  remember: (p: Pin) => void;
  invalidate: () => void;
}) {
  const phone = useSyncExternalStore(
    subscribe,
    () => small().matches,
    () => false,
  );
  const compare = r.mode === "compare";
  const [view, setView] = useState<Ranking>(
    prior?.pin.view ?? (r.mode === "compare" ? "semantic" : r.mode),
  );
  const rows = r.rankings[view];
  const previous = prior?.pin.chosen;
  const retained = previous && findHit(r, previous);
  const [chosen, choose] = useState<string | undefined>(
    retained ? previous : rows[0]?.evidence.occurrence_id,
  );
  const [why, explain] = useState(!!retained && !!prior?.pin.why);
  const operation = useProjection(r, query, invalidate);
  const [mapping, toggleMap] = useState(false);
  const opener = useRef<HTMLButtonElement>(null);
  const scroll = useRef(0);
  useEffect(() => remember({ chosen, view, why }), [remember, chosen, view, why]);
  const [open, setOpen] = useState(false);
  const selection = rows.find((h) => h.evidence.occurrence_id === chosen);
  const all = Object.values(r.rankings).flat();
  const pinned = selection ?? all.find((h) => h.evidence.occurrence_id === chosen);
  const copies = new Map<string, Set<string>>();
  for (const { evidence: e } of all) {
    if (!copies.has(e.title)) copies.set(e.title, new Set());
    copies.get(e.title)!.add(e.document_id);
  }
  const close = () => setOpen(false);
  const diagnostic =
    pinned &&
    details(
      r,
      pinned,
      rankings.find((k) => r.rankings[k]?.includes(pinned))!,
    );
  const reader = selection && (
    <Reader
      key={selection.evidence.occurrence_id}
      revision={r.collection_revision}
      hit={selection}
      refresh={refresh}
      back={phone ? close : undefined}
      why={why}
      explain={explain}
      insight={
        <Explanation r={r} hit={selection} method={view} prior={prior?.data} retry={refresh} />
      }
    />
  );
  const summary = compare && (
    <div className="vs-comparison" role="group" aria-label="Returned rankings">
      {rankings.map((name) => {
        const position =
          r.rankings[name].find((h) => h.evidence.occurrence_id === chosen)?.rank ??
          diagnostic?.[`${name}_rank`];
        return (
          <button key={name} aria-pressed={view === name} onClick={() => setView(name)}>
            {methods[name]} <b>{position ? "#" + position : "—"}</b>
            {!position && (
              <small>
                {diagnostic?.[`${name}_rank`] === null
                  ? "Unranked"
                  : name === "lexical" && !r.returned.lexical
                    ? "No keyword matches"
                    : "Outside shown results"}
              </small>
            )}
          </button>
        );
      })}
    </div>
  );
  return (
    <>
      {mapping && chosen && (
        <PassageMap
          invalidate={invalidate}
          operation={operation}
          phone={phone}
          r={r}
          query={query}
          initial={chosen}
          refresh={refresh}
          onBack={() => {
            toggleMap(false);
            requestAnimationFrame(() => {
              opener.current?.focus({ preventScroll: true });
              window.scrollTo(0, scroll.current);
            });
          }}
        />
      )}
      <section hidden={mapping} className="vs-results" aria-label="Search results">
        {previous && !retained && (
          <p className="vs-note">The previous selection is outside the new results.</p>
        )}
        {compare && (
          <div className="vs-compare">
            <div>
              <span className="vs-eyebrow">Passage rank</span>
              <strong>{pinned ? sourceName(pinned.evidence.title) : "No passage selected"}</strong>
            </div>
            {summary}
          </div>
        )}
        <div className="vs-columns">
          <div className="vs-list">
            <div className="vs-list-head">
              <h2>{methods[view]} results</h2>
              <span>
                {r.returned[view]} of {r.requested} requested
                {r.index === "hnsw" ? " · Approximate" : ""}
              </span>
              {r.index === "exact" && r.snapshot_id && chosen && (
                <button
                  ref={opener}
                  className="vs-link vi-map-button"
                  onClick={() => {
                    scroll.current = window.scrollY;
                    operation.open(chosen);
                    toggleMap(true);
                  }}
                >
                  <MapIcon /> Passage map
                </button>
              )}
            </div>
            {r.index !== "exact" && (
              <p className="vs-hint">
                For a passage map, search again with Compare or exact Meaning.
              </p>
            )}
            {rows.length === 0 && (
              <div className="vs-zero">
                <SearchX />
                <h3>{view === "lexical" ? "No keyword matches" : "No passages found"}</h3>
                <p>Try different words or another method.</p>
              </div>
            )}
            {rows.map((h) => {
              const e = h.evidence;
              const ids = Array.from(copies.get(e.title)!);
              return (
                <button
                  key={e.occurrence_id}
                  className="vs-row"
                  aria-pressed={selection === h}
                  onClick={() => {
                    choose(e.occurrence_id);
                    if (chosen !== e.occurrence_id) explain(false);
                    setOpen(phone);
                  }}
                >
                  <span className="vs-rank">{h.rank}</span>
                  <span className="vs-row-content">
                    <span className="vs-title">
                      <span>{sourceName(e.title)}</span>
                      <ChevronRight />
                    </span>
                    <span className="vs-excerpt">{e.excerpt}</span>
                    <span className="vs-row-foot">
                      <FileText />
                      <span>
                        {ids.length > 1 && "Copy " + (ids.indexOf(e.document_id) + 1) + " · "}
                        {e.filename ?? "Text note"}
                      </span>
                      <span>Page {e.page_number}</span>
                      <span className="vs-score">
                        {h.score.toFixed(4)} {units[h.score_type]}
                      </span>
                    </span>
                  </span>
                </button>
              );
            })}
          </div>
          {!phone && reader}
          {!phone && pinned && !selection && (
            <aside className="vs-note">
              The selected passage is outside this list. Select a result or increase the limit and
              search again.
            </aside>
          )}
          {phone && open && selection && (
            <Dialog full title="Read source" close={close}>
              {reader}
            </Dialog>
          )}
        </div>
      </section>
    </>
  );
}
