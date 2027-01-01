import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { ArrowLeft, ChevronRight, Diamond, Map as MapIcon } from "lucide-react";
import { call, json, problem, Problem } from "@/lib/workspace/client";
import {
  projection,
  evidenceSchema,
  type Projection,
  type MapPoint,
  type Hit,
  type Results,
} from "@/lib/workspace/contracts";
import { compatible, layout, placeLabels } from "@/lib/workspace/geometry";
import { findHit, identity } from "@/lib/workspace/scores";
import { Dialog, Failure, sourceName } from "./shared";
import { Reader } from "./reader";

function Plot({
  map,
  point,
  pick,
}: {
  map: Projection;
  point: MapPoint;
  pick: (p: MapPoint) => void;
}) {
  const container = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(400);
  const [stack, setStack] = useState<MapPoint[]>();
  useLayoutEffect(() => {
    const node = container.current!;
    const measure = () => setWidth(Math.max(170, node.clientWidth));
    measure();
    const watch = new ResizeObserver(measure);
    watch.observe(node);
    return () => watch.disconnect();
  }, []);
  const height = Math.max(226, Math.min(360, Math.round(width * 0.62)));
  const { query, groups, origin } = layout(map, width, height);
  const lead = groups.find((g) => g.points[0].semantic_rank === 1)!;
  const active = groups.find((g) => g.points.includes(point))!;
  const coincident = groups.some((g) => Math.hypot(g.x - query.x, g.y - query.y) < 9);
  // Overlapping touch targets resolve to the nearest visible center.
  function selectAt(event: React.MouseEvent<SVGSVGElement>) {
    const rect = event.currentTarget.getBoundingClientRect();
    const distance = (p: typeof active) =>
      Math.hypot(event.clientX - rect.left - p.x, event.clientY - rect.top - p.y);
    const node = groups.reduce((a, b) => (distance(a) <= distance(b) ? a : b));
    if (distance(node) > 18) return;
    if (node.points.length > 1) setStack(node.points);
    else pick(node.points[0]);
  }
  const labels = placeLabels(
    width,
    height,
    [query, ...groups],
    [
      { ...query, text: "Question" },
      { ...active, text: lead === active ? "Selected · #1" : "Selected" },
      ...(lead === active ? [] : [{ ...lead, text: "Leader" }]),
    ],
  );
  return (
    <>
      <div className="vi-plot" ref={container}>
        <svg
          width="100%"
          style={{ width: "100%", height }}
          onClick={selectAt}
          height={height}
          viewBox={`0 0 ${width} ${height}`}
          aria-label="Passage positions. Use the list below to select any passage."
          role="img"
        >
          <defs>
            <pattern
              id="pc-grid"
              patternUnits="userSpaceOnUse"
              x={origin.x}
              y={origin.y}
              width={48}
              height={48}
            >
              <path
                d="M0 48 V0 H48"
                fill="none"
                stroke="#2f303c"
                strokeWidth={1.5}
                strokeDasharray="2 5"
              />
            </pattern>
          </defs>
          <rect width={width} height={height} fill="url(#pc-grid)" />
          <path d={`M0 ${origin.y} H${width} M${origin.x} 0 V${height}`} stroke="#343542" />
          <g fill="#999aac" fontSize="11">
            <text x={10} y={17}>
              PC2 ↑
            </text>
            <text x={width - 10} y={height - 9} textAnchor="end">
              PC1 →
            </text>
          </g>
          {groups.toReversed().map((g) => (
            <g
              key={g.points[0].occurrence_id}
              transform={`translate(${g.x} ${g.y})`}
              className="vi-point"
            >
              <title>
                {g.points.length > 1
                  ? g.points.length + " passages at this position"
                  : sourceName(g.points[0].title) + " · #" + g.points[0].semantic_rank}
              </title>
              <circle r={15} fill="transparent" />
              {g === lead && (
                <circle
                  r={14}
                  fill="none"
                  stroke="#f0eefc"
                  strokeDasharray="3 3"
                  strokeWidth={1.7}
                />
              )}
              {g === active && <circle r={10.5} fill="none" stroke="#bdaeff" strokeWidth={2} />}
              <circle
                className="vi-dot"
                r={g.points.length > 99 ? 12 : g.points.length > 1 ? 9 : width < 400 ? 4 : 5.5}
                fill={g === active ? "#bdaeff" : g === lead ? "#f4f3ff" : "#9494a6"}
              />
              {g.points.length > 1 && (
                <text fill="#090a0e" textAnchor="middle" fontSize={10} fontWeight="bold" y={3}>
                  {g.points.length}
                </text>
              )}
            </g>
          ))}
          <path
            d={coincident ? "M0 -17 L17 0 L0 17 L-17 0Z" : "M0 -9 L9 0 L0 9 L-9 0Z"}
            transform={`translate(${query.x} ${query.y})`}
            fill={coincident ? "none" : "#f6f4ff"}
            stroke={coincident ? "#f6f4ff" : "#121318"}
            strokeWidth={2}
            pointerEvents="none"
          />
          {labels.map((b) => (
            <g key={b.text} pointerEvents="none">
              <rect x={b.x} y={b.y} width={b.w} height={b.h} rx="4" fill="#232131" />
              <text
                x={b.x + b.w / 2}
                y={b.y + 14.5}
                fontSize="12"
                textAnchor="middle"
                fill="#efeaff"
              >
                {b.text}
              </text>
            </g>
          ))}
        </svg>
      </div>
      <div className="vi-axes">
        <span>PC1 → {(map.variance[0] * 100).toFixed(2)}%</span>
        <span>PC2 ↑ {(map.variance[1] * 100).toFixed(2)}%</span>
        <span>{(map.retained * 100).toFixed(2)}% variance</span>
      </div>
      {stack && (
        <Dialog title="Passages at this position" close={() => setStack(undefined)}>
          <Neighbors
            points={stack}
            point={point}
            pick={(p) => {
              setStack(undefined);
              pick(p);
            }}
          />
        </Dialog>
      )}
    </>
  );
}

function Neighbors({
  points,
  point,
  pick,
}: {
  points: MapPoint[];
  point: MapPoint;
  pick: (p: MapPoint) => void;
}) {
  const list = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    const parent = list.current,
      row = parent?.querySelector<HTMLElement>('[aria-pressed="true"]');
    if (!parent || !row) return;
    const delta = row.getBoundingClientRect().top - parent.getBoundingClientRect().top;
    if (delta < 0 || delta + row.offsetHeight > parent.clientHeight) parent.scrollTop += delta - 40;
  }, [point]);
  const [cursor, move] = useState<number>();
  const current = cursor ?? (points.includes(point) ? point : points[0]).semantic_rank;
  return (
    <div
      className="vi-neighbors"
      role="group"
      aria-label="Passages by exact meaning rank"
      ref={list}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) move(undefined);
      }}
    >
      {points.map((p, i) => (
        <button
          className="vi-neighbor"
          key={p.occurrence_id}
          tabIndex={current === p.semantic_rank ? 0 : -1}
          onFocus={() => move(p.semantic_rank)}
          onKeyDown={(event) => {
            const target = {
              ArrowDown: i + 1,
              ArrowUp: i - 1,
              Home: 0,
              End: points.length - 1,
            }[event.key];
            if (target === undefined) return;
            event.preventDefault();
            const next = list.current?.children.item(target);
            if (next instanceof HTMLElement) next.focus();
          }}
          aria-pressed={p === point}
          onClick={() => pick(p)}
        >
          <span>#{p.semantic_rank}</span>
          <span>
            {sourceName(p.title)}
            <small>
              Page {p.page_number} · offset {p.source_start} · v{p.version}
            </small>
          </span>
          <span>{p.cosine.toFixed(4)} cosine</span>
          <ChevronRight />
        </button>
      ))}
    </div>
  );
}

function LinkedReader({
  invalidate,
  r,
  p,
  back,
  refresh,
}: {
  invalidate: () => void;
  r: Results;
  p: MapPoint;
  back?: () => void;
  refresh: () => void;
}) {
  const existing = findHit(r, p.occurrence_id);
  const [data, set] = useState(existing?.evidence);
  const [failure, fail] = useState<Problem>();
  const [attempt, retry] = useState(0);
  useEffect(() => {
    if (existing) return;
    const controller = new AbortController();
    call(
      "workspace/occurrence",
      evidenceSchema,
      json({
        snapshot_id: r.snapshot_id,
        collection_revision: r.collection_revision,
        occurrence_id: p.occurrence_id,
      }),
      controller.signal,
      true,
    )
      .then(({ data }) => {
        if (
          data.occurrence_id !== p.occurrence_id ||
          data.document_id !== p.document_id ||
          data.version !== p.version ||
          data.page_number !== p.page_number ||
          data.title !== p.title ||
          data.source_start !== p.source_start
        )
          throw new Problem("UNVERIFIED");
        if (!controller.signal.aborted) set(data);
      })
      .catch((e) => {
        if (controller.signal.aborted) return;
        const error = problem(e);
        if (error.status === 409 || error.code === "REVISION_CHANGED") invalidate();
        else fail(error);
      });
    return () => controller.abort();
  }, [existing, p, r, attempt, invalidate]);
  const stale = failure?.code === "UNVERIFIED";
  if (!data)
    return (
      <div className="vs-pad">
        {back && (
          <button className="vs-link" onClick={back}>
            <ArrowLeft />
            Back to map
          </button>
        )}
        {failure ? (
          <Failure
            error={failure}
            label={stale ? "Refresh and search again" : "Retry passage"}
            retry={
              stale
                ? refresh
                : () => {
                    fail(undefined);
                    retry(attempt + 1);
                  }
            }
          />
        ) : (
          "Verifying passage…"
        )}
      </div>
    );
  const hit: Hit = { rank: p.semantic_rank, score: p.cosine, score_type: "cosine", evidence: data };
  return (
    <Reader
      revision={r.collection_revision}
      hit={hit}
      refresh={refresh}
      back={back}
      mapPoint={p}
      invalidate={invalidate}
    />
  );
}

// This hook belongs to the completed search. A close during the first
// request leaves that one operation available if the map is reopened.
export function useProjection(r: Results, query: string, invalidate: () => void) {
  const [initial, start] = useState<string>();
  const [map, show] = useState<Projection>();
  const [failure, fail] = useState<Problem>();
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    if (map || !initial) return;
    const include = Array.from(new Set(Object.values(r.rankings).flat().map(identity)));
    call(
      "workspace/projection",
      projection,
      json({
        collection_revision: r.collection_revision,
        snapshot_id: r.snapshot_id,
        occurrence_id: initial,
        query,
        include,
      }),
      controller.signal,
      true,
    )
      .then(({ data }) => {
        if (!compatible(data, r) || !data.points.some((p) => p.occurrence_id === initial))
          throw new Problem("INVALID");
        if (!controller.signal.aborted) show(data);
      })
      .catch((e) => {
        if (controller.signal.aborted) return;
        const error = problem(e);
        if (error.status === 409 || error.code === "REVISION_CHANGED") invalidate();
        else fail(error);
      });
    return () => controller.abort();
  }, [r, query, initial, attempt, map, invalidate]);

  return {
    map,
    failure,
    open: (id: string) => start((previous) => previous ?? id),
    retry: () => {
      fail(undefined);
      retry((n) => n + 1);
    },
  };
}

type Props = {
  invalidate: () => void;
  r: Results;
  query: string;
  initial: string;
  phone: boolean;
  onBack: () => void;
  refresh: () => void;
  operation: ReturnType<typeof useProjection>;
};
export function PassageMap({
  r,
  query,
  initial,
  phone,
  onBack,
  refresh,
  operation,
  invalidate,
}: Props) {
  const { map, failure, retry } = operation;
  const [selected, select] = useState(initial);
  const [open, setOpen] = useState(false);
  const back = useRef<HTMLButtonElement>(null);
  useLayoutEffect(() => {
    back.current?.focus({ preventScroll: true });
    back.current?.closest("section")?.scrollIntoView({ block: "start" });
  }, []);
  const point = map?.points.find((p) => p.occurrence_id === selected);
  const pick = (p: MapPoint) => {
    select(p.occurrence_id);
    setOpen(phone);
  };
  return (
    <section
      className="vi-map"
      aria-label="Passage map"
      onKeyDown={(e) => {
        if (e.key === "Escape" && !e.currentTarget.querySelector("dialog[open]")) onBack();
      }}
    >
      <div className="vs-between vi-map-title">
        <button ref={back} className="vs-link" onClick={onBack}>
          <ArrowLeft />
          Back to results
        </button>
        <p className="vi-question" title={query}>
          {query}
        </p>
        {map && (
          <span>
            Showing {map.displayed} of {map.count} passages{map.sampled ? " · Sampled" : ""}
          </span>
        )}
      </div>
      {failure ? (
        <Failure error={failure} label="Retry map" retry={retry} />
      ) : !map || !point ? (
        <p className="vs-pad" role="status">
          Projecting passages…
        </p>
      ) : (
        <div className="vs-columns">
          <div className="vi-chart-column">
            <h2>
              <MapIcon /> Passage map
            </h2>
            <p className="vi-caption">
              The map compresses 384 dimensions into two. Meaning ranks use all 384.
            </p>
            <div className="vi-legend">
              <span>
                <Diamond size={13} />
                Question
              </span>
              <span>
                <i />
                Passage
              </span>
              <span>
                <i />
                Selected
              </span>
              <span>
                <i />
                Meaning #1
              </span>
            </div>
            <Plot map={map} point={point} pick={pick} />
            <details className="vi-note">
              <summary>How to read this map</summary>
              <p>
                PC1 and PC2 are the two directions with the most variation across all passages. The
                percentages measure preserved variation. They say nothing about search accuracy. A
                point that looks closer can score lower because the other dimensions are hidden.
              </p>
              {map.variance[1] === 0 && (
                <p>
                  {map.variance[0] === 0
                    ? "These passages have no measurable spread."
                    : "The passages vary along only one direction."}
                </p>
              )}
              {map.sampled && (
                <p>
                  The map fits all {map.count} passages and shows a stable sample including these
                  results.
                </p>
              )}
              <p>
                Use ↑ and ↓ to browse the ranked passages, then Enter to select. Numbers on dots
                indicate identical positions.
              </p>
            </details>
            <div className="vi-picked" role="status">
              Selected · #{point.semantic_rank} {sourceName(point.title)} ·{" "}
              {point.cosine.toFixed(6)} cosine
            </div>
            <Neighbors points={map.points} point={point} pick={pick} />
          </div>
          {!phone ? (
            <LinkedReader
              key={selected}
              r={r}
              p={point}
              refresh={refresh}
              invalidate={invalidate}
            />
          ) : (
            open && (
              <Dialog full title="Map passage" close={() => setOpen(false)}>
                <LinkedReader
                  invalidate={invalidate}
                  key={selected}
                  r={r}
                  p={point}
                  refresh={refresh}
                  back={() => setOpen(false)}
                />
              </Dialog>
            )
          )}
        </div>
      )}
    </section>
  );
}
