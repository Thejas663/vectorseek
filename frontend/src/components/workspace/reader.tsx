import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { ArrowLeft, BookOpen, Check, ChevronLeft, ChevronRight, Copy, Undo2 } from "lucide-react";
import { docPath, Problem } from "@/lib/workspace/client";
import {
  detail,
  pageSchema,
  type Detail,
  type Hit,
  type MapPoint,
} from "@/lib/workspace/contracts";
import { verify, citation } from "@/lib/workspace/evidence";
import { Dialog, Failure, sourceName, useRead } from "./shared";

function CopyCitation({ text }: { text: string }) {
  const [state, set] = useState<"idle" | "done" | "manual">("idle");
  return (
    <>
      <button
        className="vs-btn copy"
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(text);
            set("done");
          } catch {
            set("manual");
          }
        }}
      >
        {state === "done" ? <Check /> : <Copy />}
        {state === "done" ? "Copied" : "Copy citation"}
      </button>
      {state === "manual" && (
        <Dialog title="Copy manually" close={() => set("idle")}>
          <p className="vs-hint">Clipboard access was blocked. Select the full citation below.</p>
          <textarea
            className="vs-field"
            aria-label="Full citation"
            readOnly
            rows={8}
            value={text}
            onFocus={(e) => e.currentTarget.select()}
          />
        </Dialog>
      )}
    </>
  );
}

function PageText({
  invalidate,
  visible,
  hit,
  number,
  pages,
  refresh,
}: {
  invalidate?: () => void;
  visible: boolean;
  hit: Hit;
  number: number;
  pages: Detail["pages"];
  refresh: () => void;
}) {
  const e = hit.evidence;
  const { data, error, retry } = useRead(
    docPath(e.document_id) + "/pages/" + number + "?version=" + e.version,
    pageSchema,
  );
  const match = number === e.page_number;
  const parts = match && data ? verify(data, e) : null;
  const body = useRef<HTMLDivElement>(null);
  const mark = useRef<HTMLElement>(null);
  const positioned = useRef(false);
  useLayoutEffect(() => {
    if (visible && !positioned.current && body.current && mark.current) {
      positioned.current = true;
      const area = body.current;
      area.scrollTop +=
        mark.current.getBoundingClientRect().top - area.getBoundingClientRect().top - 52;
    }
  }, [data, visible]);
  const stale = error?.status === 409 || error?.status === 404;
  useEffect(() => {
    if (stale) invalidate?.();
  }, [stale, invalidate]);
  if (error) {
    return (
      <Failure
        error={error}
        retry={stale ? refresh : retry}
        label={stale ? "Refresh and search again" : "Retry page"}
      />
    );
  }
  if (!data) return <p className="vs-pad">Opening page {number}…</p>;
  if (
    data.document_id !== e.document_id ||
    data.file_revision !== e.file_revision ||
    data.version !== e.version ||
    data.number !== number ||
    data.page_id !== pages[number - 1]?.page_id ||
    data.page_text_revision !== pages[number - 1]?.page_text_revision ||
    (match && !parts)
  ) {
    return (
      <Failure error={new Problem("UNVERIFIED")} retry={refresh} label="Refresh and search again" />
    );
  }
  return (
    <>
      <div className="vs-page" tabIndex={0} ref={body} aria-label={"Source text on page " + number}>
        {parts ? (
          <div
            className={
              "vs-original" + (!parts.before && !parts.after.trim() ? " vs-full-page" : "")
            }
          >
            {parts.before}
            <mark
              ref={mark}
              className={parts.match.length > data.text.length * 0.75 ? "entire" : ""}
            >
              <span aria-hidden="true" className="vs-marker" data-rank={hit.rank} />
              {parts.match}
            </mark>
            {parts.after}
          </div>
        ) : data.text.trim() ? (
          <div className="vs-original">{data.text}</div>
        ) : (
          <p>No text on page {number}. Scanned pages may require OCR.</p>
        )}
      </div>
      <div className="vs-reader-foot">
        <span>
          Page {number} of {pages.length} · v{e.version}
        </span>
        {parts && <CopyCitation text={citation(e)} />}
      </div>
    </>
  );
}

export function Reader({
  invalidate,
  hit,
  revision,
  refresh,
  back,
  insight,
  why,
  explain,
  mapPoint,
}: {
  hit: Hit;
  revision: number;
  refresh: () => void;
  back?: () => void;
  insight?: ReactNode;
  why?: boolean;
  explain?: (on: boolean) => void;
  mapPoint?: MapPoint;
  invalidate?: () => void;
}) {
  const e = hit.evidence;
  const [number, setPage] = useState(e.page_number);
  const [expanded, setExpanded] = useState(false);
  const longTitle = e.title.length > 45 || (e.filename?.length ?? 0) > 45;
  const { data: doc, error, retry } = useRead(docPath(e.document_id), detail);
  const outdated = error?.status === 404 || error?.status === 409;
  const stale =
    doc &&
    (doc.id !== e.document_id ||
      doc.collection_revision !== revision ||
      doc.title !== e.title ||
      doc.filename !== e.filename ||
      doc.version !== e.version ||
      doc.file_revision !== e.file_revision ||
      doc.pages[e.page_number - 1]?.page_id !== e.page_id ||
      doc.pages[e.page_number - 1]?.page_text_revision !== e.page_text_revision);
  useEffect(() => {
    if (stale || outdated) invalidate?.();
  }, [stale, outdated, invalidate]);
  return (
    <aside className="vs-reader" aria-label="Source reader">
      {back && (
        <button className="vs-link vs-back" onClick={back}>
          <ArrowLeft />
          {mapPoint ? "Back to map" : "Back to results"}
        </button>
      )}
      {explain && (
        <div className="vi-tabs" role="group" aria-label="Inspect passage">
          <button aria-pressed={!why} onClick={() => explain(false)}>
            <BookOpen /> Source
          </button>
          <button aria-pressed={!!why} onClick={() => explain(true)}>
            Why this result?
          </button>
        </div>
      )}
      {why && insight}
      <div className="vi-source" hidden={why}>
        <div className="vs-reader-head">
          <div className="vs-between">
            <span className="vs-eyebrow">
              <BookOpen />
              {mapPoint ? "Meaning #" + mapPoint.semantic_rank : "Source"}
            </span>
            <div className="vs-cluster">
              {doc && doc.page_count > 1 && !stale && (
                <button
                  className="vs-icon"
                  aria-label="Previous page"
                  disabled={number === 1}
                  onClick={() => setPage(number - 1)}
                >
                  <ChevronLeft />
                </button>
              )}
              <span className="vs-page-label">Page {number}</span>
              {doc && doc.page_count > 1 && !stale && (
                <button
                  className="vs-icon"
                  aria-label="Next page"
                  disabled={number === doc.page_count}
                  onClick={() => setPage(number + 1)}
                >
                  <ChevronRight />
                </button>
              )}
            </div>
          </div>
          <h2 className={longTitle && !expanded ? "vs-short" : undefined}>{sourceName(e.title)}</h2>
          {mapPoint && (
            <p className="vi-cos">{mapPoint.cosine.toFixed(6)} cosine · Exact ranking</p>
          )}
          <div className={longTitle && !expanded ? "vs-meta vs-short" : "vs-meta"}>
            {e.filename || "Text note"}
            {doc?.kind === "pdf" && " · Extracted PDF text"}
          </div>
          {longTitle && (
            <button
              className="vs-link"
              aria-expanded={expanded}
              onClick={() => setExpanded(!expanded)}
            >
              {expanded ? "Collapse title" : "Show full title"}
            </button>
          )}
          {number !== e.page_number && (
            <button className="vs-link" onClick={() => setPage(e.page_number)}>
              <Undo2 />
              Return to match
            </button>
          )}
        </div>
        {error ? (
          <Failure
            error={error}
            retry={outdated ? refresh : retry}
            label={outdated ? "Refresh and search again" : "Retry source"}
          />
        ) : stale ? (
          <Failure
            error={new Problem("STALE_CITATION")}
            retry={refresh}
            label="Refresh and search again"
          />
        ) : !doc ? (
          <p className="vs-pad">Opening source…</p>
        ) : (
          <PageText
            key={number}
            visible={!why}
            hit={hit}
            number={number}
            pages={doc.pages}
            refresh={refresh}
            invalidate={invalidate}
          />
        )}
      </div>
    </aside>
  );
}
