"use client";

import Image from "next/image";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  ArrowUpRight,
  ChevronDown,
  Database,
  Files,
  History as Clock,
  Info,
  RefreshCw,
  Search,
} from "lucide-react";
import { apiUrl, repository } from "@/lib/config";
import { call, json, Problem, problem } from "@/lib/workspace/client";
import {
  consistent,
  methods,
  results,
  workspaceStatus,
  type Entry,
  type Results,
  type Status,
} from "@/lib/workspace/contracts";
import { defaults, options, restore, type Draft } from "@/lib/workspace/options";
import { SearchForm } from "./search-form";
import { ResultList, type Pin, type Previous } from "./results";
import { findHit } from "@/lib/workspace/scores";
import { Documents } from "./documents";
import { History } from "./history";
import { Dialog, Failure, plural } from "./shared";

const sections = { Search, Documents: Files, History: Clock };
type View = keyof typeof sections;
type Completed = { id: number; data: Results; draft: Draft; previous?: number; prior?: Previous };
const demo = process.env.NEXT_PUBLIC_WORKSPACE === "demo";

export function Workspace() {
  const [view, setView] = useState<View>("Search");
  const [status, setStatus] = useState<Status>();
  const [offline, setOffline] = useState<Problem>();
  const [disabled, setDisabled] = useState(false);
  const [epoch, setEpoch] = useState(0);
  const [draft, setDraft] = useState(defaults);
  const [done, setDone] = useState<Completed>();
  const [pending, setPending] = useState(false);
  const [failure, setFailure] = useState<Problem>();
  const [notice, setNotice] = useState("");
  const [info, setInfo] = useState(false);
  const serial = useRef(0);
  const pin = useRef<Pin | undefined>(undefined);
  const remember = useCallback((p: Pin) => {
    pin.current = p;
  }, []);
  const invalidate = useCallback(() => {
    setDone(undefined);
    setFailure(new Problem("STALE_MAP"));
  }, []);
  const active = useRef(false);
  const revision = useRef<number | undefined>(undefined);
  const refreshing = useRef<Promise<Status | undefined> | null>(null);
  const refresh = useCallback(() => {
    if (refreshing.current) return refreshing.current;
    const operation = call("workspace/status", workspaceStatus)
      .then(({ data }) => {
        setOffline(undefined);
        setDisabled(!data.enabled);
        if (!data.enabled) {
          setStatus(undefined);
          setDone(undefined);
          return;
        }
        if (revision.current !== undefined && revision.current !== data.collection_revision) {
          setDone(undefined);
          setNotice("The collection changed. Search again to see current passages.");
        }
        revision.current = data.collection_revision;
        setDone((last) =>
          last?.data.snapshot_id && last.data.snapshot_id !== data.snapshot_id ? undefined : last,
        );
        setStatus(data);
        setEpoch((n) => n + 1);
        return data;
      })
      .catch((error) => {
        setOffline(problem(error));
        setDone(undefined);
        return undefined;
      })
      .finally(() => {
        refreshing.current = null;
      });
    refreshing.current = operation;
    return operation;
  }, []);
  useEffect(() => {
    const check = () => {
      if (document.visibilityState === "visible" && !active.current) void refresh();
    };
    void refresh();
    document.addEventListener("visibilitychange", check);
    window.addEventListener("focus", check);
    window.addEventListener("pageshow", check);
    return () => {
      document.removeEventListener("visibilitychange", check);
      window.removeEventListener("focus", check);
      window.removeEventListener("pageshow", check);
    };
  }, [refresh]);
  function navigate(next: View) {
    setView(next);
    setNotice("");
    setFailure(undefined);
    if (next !== view && !pending) void refresh();
  }
  function saved(rev: number, message: string) {
    revision.current = rev;
    setDone(undefined);
    setFailure(undefined);
    setNotice(message);
    void refresh();
  }
  async function search(save: boolean, submitted = draft, previous?: number, lean = false) {
    if (active.current) return;
    const body = options(submitted, save, !!status?.score_details && !lean);
    if (!body.success) {
      setFailure(new Problem("INVALID_QUERY"));
      return;
    }
    const id = ++serial.current;
    const current = pin.current;
    active.current = true;
    setPending(true);
    setDone(undefined);
    setFailure(undefined);
    setNotice("");
    try {
      const { data } = await call("search", results, json(body.data), undefined, !save);
      if (!consistent(data, body.data)) throw new Problem("INVALID");
      if (serial.current !== id) return;
      revision.current = data.collection_revision;
      const same =
        done &&
        current &&
        submitted.mode === "compare" &&
        done.draft.mode === "compare" &&
        done.draft.query === submitted.query &&
        done.draft.limit === submitted.limit &&
        done.draft.weight !== submitted.weight &&
        data.snapshot_id &&
        done.data.snapshot_id === data.snapshot_id &&
        done.data.collection_revision === data.collection_revision;
      const retained = same && current.chosen && findHit(data, current.chosen);
      const compatible =
        same &&
        (!retained ||
          JSON.stringify(retained.evidence) ===
            JSON.stringify(findHit(done.data, current.chosen!)?.evidence));
      setDone({
        id,
        data,
        draft: submitted,
        previous,
        prior: compatible ? { pin: current, data: done.data } : undefined,
      });
      if (save) setNotice("Search saved to History.");
      void refresh();
    } catch (e) {
      const p = problem(e);
      setFailure(p);
      if (save && (!p.status || p.status === 500))
        setNotice("Check History before saving again. The reply could not be confirmed.");
      if (p.code === "REVISION_CHANGED") void refresh();
    } finally {
      if (serial.current === id) {
        setPending(false);
        active.current = false;
      }
    }
  }
  function replay(entry: Entry) {
    const next = restore(entry.request);
    setView("Search");
    setDraft(next);
    void search(false, next, entry.collection_revision);
  }
  const empty = status?.documents === 0;
  const changed = done && JSON.stringify(done.draft) !== JSON.stringify(draft);
  const visible = status && !disabled;
  return (
    <div className="vs">
      <header>
        <div className="vs-width vs-header">
          <Link href="/" className="brand flex items-center gap-2.5 font-semibold">
            <Image src="/mark.svg" width={29} height={28} alt="" />
            VectorSeek
          </Link>
          <nav aria-label="Workspace">
            {(Object.keys(sections) as View[]).map((name) => {
              const Icon = sections[name];
              return (
                <button
                  key={name}
                  aria-current={view === name ? "page" : undefined}
                  disabled={!visible || pending}
                  onClick={() => navigate(name)}
                >
                  <Icon />
                  {name}
                </button>
              );
            })}
          </nav>
          <button className="vs-info" onClick={() => setInfo(true)}>
            <Database />
            {disabled ? "Preview" : demo ? "Temporary demo" : "Personal collection"}
            <ChevronDown />
          </button>
        </div>
      </header>
      <main className="vs-width">
        {notice && (
          <div className="vs-note" role="status">
            {notice}
          </div>
        )}
        {offline && <Failure error={offline} retry={refresh} label="Retry connection" />}
        {disabled ? (
          <div className="vs-zero">
            <Info />
            <h1>Preview mode</h1>
            <p>Start the full site and open its printed address.</p>
            <code>./scripts/workspace-web.sh --demo</code>
          </div>
        ) : !status ? (
          !offline && <p className="vs-pad">Opening your collection…</p>
        ) : (
          <>
            {view === "Documents" || (view === "Search" && empty) ? (
              <Documents
                status={status}
                epoch={epoch}
                saved={(rev, msg) => {
                  if (view === "Search") setView("Documents");
                  saved(rev, msg);
                }}
                refresh={() => {
                  // A lost first-save reply may change an empty collection into a nonempty one.
                  // Keep the editor mounted while reconciling so its draft survives that transition.
                  setView("Documents");
                  void refresh();
                }}
                empty={empty}
              />
            ) : view === "History" ? (
              <History epoch={epoch} replay={replay} revision={status.collection_revision} />
            ) : (
              <>
                <SearchForm
                  draft={draft}
                  change={(value) => {
                    setDraft(value);
                    setFailure(undefined);
                  }}
                  submit={search}
                  pending={pending}
                  compact={!!done || pending || !!failure}
                  demo={demo}
                  status={status}
                />
                <div role="status" className={pending ? "vs-loading" : "sr-only"}>
                  {pending
                    ? status.ready[draft.mode]
                      ? "Searching the collection…"
                      : draft.mode === "lexical"
                        ? "Preparing the keyword index…"
                        : "Preparing local search. The first search can take a few seconds…"
                    : done
                      ? Object.entries(done.data.returned)
                          .map(
                            ([name, n]) =>
                              methods[name as keyof typeof methods] + " " + plural(n, "result"),
                          )
                          .join(", ")
                      : ""}
                </div>
                {failure && (
                  <div className="vs-error">
                    <Failure error={failure} retry={() => search(false)} label="Retry search" />
                    {failure.code === "RESULT_TOO_LARGE" && (
                      <button
                        className="vs-link"
                        onClick={() => search(false, draft, undefined, true)}
                      >
                        Retry without score details
                      </button>
                    )}
                    {failure.code === "MODEL_UNAVAILABLE" && (
                      <button
                        className="vs-link"
                        onClick={() => setDraft({ ...draft, mode: "lexical" })}
                      >
                        Switch to Keyword
                      </button>
                    )}
                  </div>
                )}
                {done && (
                  <>
                    {changed && (
                      <p className="vs-note">
                        Showing previous {methods[done.draft.mode]} results for “{done.draft.query}
                        ”.{" "}
                        {done.data.alpha !== null && (
                          <>Applied weight {done.data.alpha.toFixed(2)}. </>
                        )}
                        Submit to apply changes.
                      </p>
                    )}
                    {done.previous !== undefined &&
                      done.previous !== done.data.collection_revision && (
                        <p className="vs-note">
                          Replayed on current sources · Revision {done.previous} →{" "}
                          {done.data.collection_revision}
                        </p>
                      )}
                    <ResultList
                      key={done.id}
                      results={done.data}
                      query={done.draft.query}
                      prior={done.prior}
                      remember={remember}
                      invalidate={invalidate}
                      refresh={async () => {
                        setDone(undefined);
                        if (await refresh()) void search(false, done.draft);
                      }}
                    />
                  </>
                )}
              </>
            )}
          </>
        )}
      </main>
      <footer className="vs-width vs-between">
        <span>
          {disabled
            ? "Preview · Workspace disabled."
            : demo
              ? "Temporary demo · Changes disappear when the launcher stops."
              : "Personal collection · Stored locally in plaintext SQLite."}
        </span>
        <button className="vs-link" onClick={() => setInfo(true)}>
          <Info />
          Workspace details
        </button>
      </footer>
      {info && (
        <Dialog title="Workspace details" close={() => setInfo(false)}>
          <h3>{disabled ? "Preview" : demo ? "Temporary demo" : "Personal collection"}</h3>
          <p>
            {disabled
              ? "Launch the full site to search your documents."
              : demo
                ? "The demo starts with cricket notes. Changes disappear when the launcher stops."
                : "Changes persist on this computer across restarts."}
          </p>
          {status && (
            <p className="vs-hint">
              {plural(status.documents, "document")} · Revision {status.collection_revision} ·{" "}
              {status.ready.semantic
                ? "Meaning ready"
                : status.indexed_revision === null
                  ? "Waiting for indexing"
                  : "Meaning starts on demand"}
            </p>
          )}
          <p className="vs-hint">
            SQLite holds extracted text and explicitly saved searches in plaintext. File bytes and
            embeddings are discarded. Deleting a document leaves saved queries in history.
          </p>
          <button
            className="vs-link"
            onClick={() => {
              setInfo(false);
              void refresh();
            }}
          >
            <RefreshCw />
            Refresh collection
          </button>
          <div className="vs-cluster">
            <a className="vs-link" href={apiUrl + "/docs"} target="_blank" rel="noreferrer">
              API docs
              <ArrowUpRight />
            </a>
            <a className="vs-link" href={repository} target="_blank" rel="noreferrer">
              GitHub
              <ArrowUpRight />
            </a>
          </div>
        </Dialog>
      )}
    </div>
  );
}
