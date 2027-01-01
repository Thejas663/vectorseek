import { useEffect, useRef, useState, type ReactNode } from "react";
import type { z } from "zod";
import { ChevronLeft, ChevronRight, X } from "lucide-react";
import { call, problem, type Problem } from "@/lib/workspace/client";

export function useRead<T>(path: string, schema: z.ZodType<T>, epoch = 0) {
  const [attempt, retry] = useState(0);
  const key = JSON.stringify([path, epoch, attempt]);
  const [stored, set] = useState<{
    key: string;
    data?: T;
    etag?: string | null;
    error?: Problem;
  }>();
  useEffect(() => {
    const controller = new AbortController();
    call(path, schema, {}, controller.signal).then(
      (value) => {
        if (!controller.signal.aborted) set({ key, ...value });
      },
      (e) => {
        if (!controller.signal.aborted) set({ key, error: problem(e) });
      },
    );
    return () => controller.abort();
  }, [key, path, schema]);
  return { ...(stored?.key === key ? stored : {}), retry: () => retry((a) => a + 1) };
}

export function Dialog({
  title,
  close,
  children,
  busy = false,
  full = false,
}: {
  title: string;
  close: () => void;
  children: ReactNode;
  busy?: boolean;
  full?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const node = ref.current!;
    const trigger = document.activeElement;
    const position = window.scrollY;
    node.showModal();
    return () => {
      node.close();
      if (trigger instanceof HTMLElement && trigger.isConnected) {
        trigger.focus({ preventScroll: true });
        if (full) window.scrollTo(0, position);
      }
    };
  }, [full]);
  return (
    <dialog
      ref={ref}
      className={full ? "vs-modal vs-mobile" : "vs-modal"}
      aria-label={title}
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) close();
      }}
    >
      {!full && (
        <div className="vs-modal-title">
          <h2>{title}</h2>
          <button className="vs-icon" aria-label="Close" onClick={close} disabled={busy}>
            <X />
          </button>
        </div>
      )}
      {children}
    </dialog>
  );
}

export function Failure({
  error,
  retry,
  label = "Retry",
}: {
  error: Problem;
  retry?: () => void;
  label?: string;
}) {
  return (
    <div className="vs-alert">
      <span role="alert">{error.message}</span>
      {retry && (
        <button type="button" className="vs-link" onClick={retry}>
          {label}
        </button>
      )}
    </div>
  );
}
export const limit = 10;
export function Pager({
  offset,
  total,
  change,
}: {
  offset: number;
  total: number;
  change: (n: number) => void;
}) {
  if (total <= limit && offset === 0) return null;
  return (
    <div className="vs-pager">
      <button disabled={!offset} className="vs-btn" onClick={() => change(offset - limit)}>
        <ChevronLeft />
        Previous
      </button>
      <span>
        {offset + 1}–{Math.min(offset + limit, total)} of {total}
      </span>
      <button
        disabled={offset + limit >= total}
        className="vs-btn"
        onClick={() => change(offset + limit)}
      >
        Next
        <ChevronRight />
      </button>
    </div>
  );
}

export function plural(n: number, unit: string) {
  return n + " " + unit + (n === 1 ? "" : "s");
}
export function sourceName(title: string) {
  if (!/^\d+-[\w-]+\.(txt|md|markdown|pdf)$/i.test(title)) return title;
  return (
    title
      .replace(/^\d+-/, "")
      .replace(/\.(txt|md|markdown|pdf)$/i, "")
      .replaceAll(/[-_]+/g, " ")
      .replace(/^./, (s) => s.toUpperCase()) || title
  );
}
