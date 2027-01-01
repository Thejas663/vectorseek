import { useRef, useState } from "react";
import { ChevronRight, FilePlus2, FileText, PenLine, Plus, Trash2, Upload } from "lucide-react";
import { call, docPath, json, problem, Problem } from "@/lib/workspace/client";
import {
  detail,
  documents,
  filePreview,
  mutation,
  pageSchema,
  textPreview,
  type Detail,
  type Status,
  type Summary,
} from "@/lib/workspace/contracts";
import { Dialog, Failure, limit, Pager, plural, sourceName, useRead } from "./shared";

type Kind = "note" | "file";
type Saved = (revision: number, message: string) => void;
type Props = { close: () => void; saved: Saved; reconcile: () => void };
type Inspected = { doc: Detail; etag: string; text: string };

function checkTag(doc: Detail, etag: string | null) {
  if (etag !== '"' + doc.version + '"') throw new Problem("INVALID");
  return etag;
}
async function inspect(id: string): Promise<Inspected> {
  const path = docPath(id);
  const { data: doc, etag } = await call(path, detail);
  if (doc.id !== id) throw new Problem("INVALID");
  const tag = checkTag(doc, etag);
  let text = "";
  if (doc.kind === "text") {
    const { data } = await call(path + "/pages/1?version=" + doc.version, pageSchema);
    if (
      data.document_id !== id ||
      data.number !== 1 ||
      data.version !== doc.version ||
      data.file_revision !== doc.file_revision ||
      data.page_id !== doc.pages[0].page_id ||
      data.page_text_revision !== doc.pages[0].page_text_revision
    )
      throw new Problem("INVALID");
    text = data.text;
  }
  return { doc, etag: tag, text };
}
function warnings(doc: Detail) {
  return doc.warnings
    .map(
      (w) =>
        "Page " +
        w.page_number +
        (w.code === "hard_split"
          ? " includes a split word."
          : " has no extracted text. Scans may require OCR."),
    )
    .join(" ");
}
function validate(kind: Kind, title: string, text: string, file?: File) {
  if (Array.from(title).length > 200) return "Keep the title within 200 characters.";
  if (kind === "note") {
    if (!title.trim() || !text.trim()) return "Add a title and some text.";
    if (Array.from(text).length > 100000) return "Shorten the note to 100,000 characters.";
  } else {
    if (!file || !file.size) return "Choose a nonempty file.";
    if (file.size > 5 * 1024 ** 2) return "Choose a file up to 5 MiB.";
    if (!/\.(txt|md|markdown|pdf)$/i.test(file.name)) return "Choose a TXT, Markdown or PDF file.";
  }
}
function Editor({
  initial,
  kind,
  close,
  saved,
  reconcile,
}: Props & { initial?: Inspected; kind: Kind }) {
  const [base, setBase] = useState(initial);
  const [type, setType] = useState(kind);
  const [title, setTitle] = useState(base?.doc.title ?? "");
  const [text, setText] = useState(base?.text ?? "");
  const [file, setFile] = useState<File>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Problem>();
  const [feedback, setFeedback] = useState("");
  const [ambiguous, setAmbiguous] = useState(false);
  const [review, setReview] = useState<Inspected>();
  const locked = useRef(false);
  function clear() {
    setFeedback("");
    if (!error || ![404, 412, 428].includes(error.status)) setError(undefined);
  }
  const existing = base?.doc;
  const blocked = ambiguous || !!review || (!!error && [404, 412, 428].includes(error.status));
  async function send(preview: boolean) {
    if (locked.current || blocked) return;
    setError(undefined);
    const issue = validate(type, title, text, file);
    if (issue) {
      setFeedback(issue);
      return;
    }
    locked.current = true;
    setBusy(true);
    setFeedback("");
    try {
      const path = existing ? docPath(existing.id) : "documents";
      const method = existing ? "PUT" : "POST";
      let body: RequestInit;
      if (type === "note") {
        body = json(
          { title: title.trim(), text, config: existing?.config },
          preview ? "POST" : method,
          preview ? undefined : base?.etag,
        );
      } else {
        const data = new FormData();
        data.append("file", file!);
        if (title.trim()) data.append("title", title.trim());
        if (existing)
          for (const [key, value] of Object.entries(existing.config))
            data.append(key, String(value));
        body = {
          method: preview ? "POST" : method,
          body: data,
          headers: base && !preview ? { "If-Match": base.etag } : {},
        };
      }
      if (preview) {
        if (type === "file") {
          const { data } = await call("ingestion/preview-file", filePreview, body);
          setFeedback(
            plural(data.page_count, "page") +
              " · " +
              plural(data.passage_count, "passage") +
              " · " +
              plural(data.warnings.length, "warning") +
              ". Nothing saved.",
          );
        } else {
          const { data } = await call("ingestion/preview", textPreview, body);
          setFeedback(plural(data.passage_count, "passage") + ". Nothing saved.");
        }
        return;
      }
      const { data } = await call(path + (type === "file" ? "/file" : ""), mutation, body);
      if (
        data.deleted ||
        data.version !== (existing?.version ?? 0) + 1 ||
        (existing && data.id !== existing.id)
      )
        throw new Problem("INVALID");
      let info = "";
      try {
        const { data: doc } = await call(docPath(data.id), detail);
        if (doc.version !== data.version || doc.id !== data.id) throw new Problem("INVALID");
        info = warnings(doc);
      } catch {
        info = "Saved, but details could not be refreshed. Check Documents.";
      }
      saved(
        data.collection_revision,
        "Document saved. The next search rebuilds the index. " + info,
      );
    } catch (e) {
      const failure = problem(e);
      setError(failure);
      if (!preview && (!failure.status || failure.status === 500)) {
        setAmbiguous(true);
        reconcile();
      }
    } finally {
      setBusy(false);
      locked.current = false;
    }
  }
  async function refresh() {
    setBusy(true);
    try {
      setReview(await inspect(existing!.id));
      setError(undefined);
    } catch (e) {
      setError(problem(e));
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog
      busy={busy}
      title={existing ? (type === "note" ? "Edit note" : "Replace file") : "Add document"}
      close={close}
    >
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void send(false);
        }}
      >
        <fieldset disabled={busy}>
          {!existing && (
            <div className="vs-modes">
              <button
                type="button"
                aria-pressed={type === "note"}
                onClick={() => {
                  setType("note");
                  clear();
                }}
              >
                <PenLine />
                Paste text
              </button>
              <button
                type="button"
                aria-pressed={type === "file"}
                onClick={() => {
                  setType("file");
                  clear();
                }}
              >
                <Upload />
                Choose file
              </button>
            </div>
          )}
          <label>
            Title {type === "file" && !existing && "(optional)"}
            <input
              autoComplete="off"
              className="vs-field"
              value={title}
              onChange={(e) => {
                setTitle(e.target.value);
                clear();
              }}
              placeholder={type === "file" ? "Use filename" : "Document title"}
            />
          </label>
          {type === "note" ? (
            <label>
              Note text
              <textarea
                className="vs-field"
                rows={6}
                value={text}
                onChange={(e) => {
                  setText(e.target.value);
                  clear();
                }}
                placeholder="Paste or type your document"
                spellCheck={false}
              />
              <span className="vs-hint">
                {Array.from(text).length.toLocaleString("en-US")} / 100,000 characters
              </span>
            </label>
          ) : (
            <label>
              Local file
              <input
                className="vs-file"
                type="file"
                accept=".pdf,.txt,.md,.markdown"
                onChange={(e) => {
                  setFile(e.target.files?.[0]);
                  clear();
                }}
              />
              {file && (
                <span>
                  {file.name} · {file.size.toLocaleString("en-US")} bytes
                  <br />
                </span>
              )}
              <span className="vs-hint">
                Trusted PDF, UTF-8 TXT or Markdown · 5 MiB · 30 PDF pages. Scans may require OCR.
              </span>
            </label>
          )}
          <p className="vs-hint">Only Save writes to local plaintext storage.</p>
          {feedback && (
            <p role="status" className="vs-note">
              {feedback}
            </p>
          )}
          {error && (
            <Failure
              error={error}
              retry={existing && [412, 428].includes(error.status) ? refresh : undefined}
              label="Review latest version"
            />
          )}
          {review && (
            <div className="vs-note">
              <strong>
                Latest version {review.doc.version} · {review.doc.title}
              </strong>
              <p className="vs-review">{review.text || review.doc.filename}</p>
              <button
                type="button"
                className="vs-link"
                onClick={() => {
                  setBase(review);
                  setReview(undefined);
                  setFeedback("Review your draft before replacing this version.");
                }}
              >
                Keep my draft and edit version {review.doc.version}
              </button>
            </div>
          )}
          {ambiguous && (
            <p className="vs-note">
              Save could not be confirmed. Check Documents before creating another copy.
            </p>
          )}
          <div className="vs-actions">
            <button type="button" className="vs-link" onClick={close}>
              {ambiguous ? "Check documents" : "Cancel"}
            </button>
            <button type="button" className="vs-btn" disabled={blocked} onClick={() => send(true)}>
              Preview
            </button>
            <button className="vs-main" disabled={blocked}>
              {busy ? "Working…" : "Save"}
            </button>
          </div>
        </fieldset>
      </form>
    </Dialog>
  );
}

function Inspect({ item, close, saved, reconcile }: Props & { item: Summary }) {
  const { data: doc, etag, error, retry } = useRead(docPath(item.id), detail);
  const [action, setAction] = useState<"view" | "delete">("view");
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<Problem>();
  const [editing, setEditing] = useState<Inspected>();
  const [uncertain, setUncertain] = useState(false);
  if (editing)
    return (
      <Editor
        initial={editing}
        kind={editing.doc.kind === "text" ? "note" : "file"}
        close={close}
        saved={saved}
        reconcile={reconcile}
      />
    );
  async function edit() {
    setBusy(true);
    try {
      const current = await inspect(item.id);
      if (current.etag !== etag) throw new Problem("STALE_VERSION", 412);
      setEditing(current);
    } catch (e) {
      setFailure(problem(e));
    } finally {
      setBusy(false);
    }
  }
  async function remove() {
    if (!doc || busy || uncertain) return;
    setBusy(true);
    try {
      const { data } = await call(docPath(doc.id), mutation, {
        method: "DELETE",
        headers: { "If-Match": checkTag(doc, etag ?? null) },
      });
      if (!data.deleted || data.id !== doc.id) throw new Problem("INVALID");
      saved(data.collection_revision, "Document deleted. Saved searches are unchanged.");
    } catch (e) {
      const p = problem(e);
      setFailure(p);
      if (!p.status || p.status === 500) {
        setUncertain(true);
        reconcile();
      }
    } finally {
      setBusy(false);
    }
  }
  const valid = doc?.id === item.id && etag === '"' + doc.version + '"';
  return (
    <Dialog
      title={action === "delete" ? "Delete document?" : "Document details"}
      close={close}
      busy={busy}
    >
      {error ? (
        <Failure error={error} retry={retry} />
      ) : !doc ? (
        <p>Opening document…</p>
      ) : !valid ? (
        <Failure error={new Problem("INVALID")} retry={retry} />
      ) : (
        <>
          <h3>{doc.title}</h3>
          <p className="vs-hint">
            {doc.filename ?? "Text note"} · Version {doc.version} · {doc.characters} characters
          </p>
          <details>
            <summary>Document reference</summary>
            <code>{doc.id}</code>
          </details>
          {action === "delete" ? (
            <p>
              Remove this document and all its pages? This cannot be undone. Saved queries remain in
              history.
            </p>
          ) : (
            <>
              <p className="vs-hint">
                {plural(doc.occurrences, "passage window")} · {doc.config.max_chunk_chars}{" "}
                characters per chunk · {doc.config.overlap_chars} overlap
              </p>
              <div className="vs-review">
                {doc.pages.map((p) => (
                  <div key={p.number} className="vs-between">
                    <span>Page {p.number}</span>
                    <span>
                      {plural(p.characters, "character")} · {plural(p.occurrences, "window")}
                    </span>
                  </div>
                ))}
              </div>
              {doc.warnings.length > 0 && <p className="vs-note">{warnings(doc)}</p>}
            </>
          )}
          {failure && (
            <Failure
              error={failure}
              retry={
                uncertain
                  ? undefined
                  : () => {
                      retry();
                      setAction("view");
                      setFailure(undefined);
                    }
              }
              label="Refresh details"
            />
          )}
          {uncertain && <p>Deletion could not be confirmed. Check Documents.</p>}
          <div className="vs-actions">
            {action === "delete" ? (
              <>
                <button className="vs-link" disabled={busy} onClick={close}>
                  Cancel
                </button>
                <button className="vs-main" disabled={busy || !!failure} onClick={remove}>
                  Confirm deletion
                </button>
              </>
            ) : (
              <>
                <button className="vs-link" disabled={busy} onClick={() => setAction("delete")}>
                  <Trash2 />
                  Delete
                </button>
                <button className="vs-main" disabled={busy} onClick={edit}>
                  <PenLine />
                  {doc.kind === "text" ? "Edit note" : "Replace file"}
                </button>
              </>
            )}
          </div>
        </>
      )}
    </Dialog>
  );
}

export function Documents({
  status,
  epoch,
  saved,
  refresh,
  empty = false,
}: {
  status: Status;
  epoch: number;
  saved: Saved;
  refresh: () => void;
  empty?: boolean;
}) {
  const [offset, setOffset] = useState(0);
  const [editor, setEditor] = useState<Kind>();
  const [item, setItem] = useState<Summary>();
  const close = () => {
    setEditor(undefined);
    setItem(undefined);
  };
  function done(revision: number, message: string) {
    close();
    setOffset(0);
    saved(revision, message);
  }
  const props = { close, saved: done, reconcile: refresh };
  return (
    <section className={"vs-library" + (empty ? " vs-empty" : "")}>
      {empty ? (
        <>
          <FilePlus2 className="vs-large" />
          <h1>Add your first document</h1>
          <p>Save a note or a file to start searching this collection.</p>
          <div className="vs-cluster">
            <button className="vs-main" onClick={() => setEditor("note")}>
              <PenLine />
              Paste text
            </button>
            <button className="vs-btn" onClick={() => setEditor("file")}>
              <Upload />
              Choose file
            </button>
          </div>
        </>
      ) : (
        <>
          <div className="vs-between">
            <h1>Documents</h1>
            <button className="vs-main" onClick={() => setEditor("note")}>
              <Plus />
              Add document
            </button>
          </div>
        </>
      )}
      <p className="vs-hint vs-usage">
        <span>{status.documents} / 32 documents</span>
        <span>{status.characters.toLocaleString("en-US")} / 500,000 characters</span>
        <span>{status.occurrences.toLocaleString("en-US")} / 8,192 passage windows</span>
      </p>
      {!empty && (
        <DocumentRows
          offset={offset}
          change={setOffset}
          epoch={epoch}
          revision={status.collection_revision}
          refresh={refresh}
          select={setItem}
        />
      )}
      {editor && <Editor {...props} kind={editor} />}
      {item && <Inspect {...props} item={item} />}
    </section>
  );
}
function DocumentRows({
  offset,
  change,
  epoch,
  revision,
  refresh,
  select,
}: {
  offset: number;
  change: (n: number) => void;
  epoch: number;
  revision: number;
  refresh: () => void;
  select: (item: Summary) => void;
}) {
  const { data, error, retry } = useRead(
    "documents?limit=" + limit + "&offset=" + offset,
    documents,
    epoch,
  );
  if (error) return <Failure error={error} retry={retry} />;
  if (!data) return <p>Loading documents…</p>;
  if (data.collection_revision !== revision)
    return (
      <Failure error={new Problem("REVISION_CHANGED")} retry={refresh} label="Refresh collection" />
    );
  if (!data.items.length)
    return (
      <button className="vs-link" onClick={() => change(0)}>
        Return to first page
      </button>
    );
  return (
    <div className="vs-items">
      {data.items.map((item, i) => (
        <button className="vs-item" key={item.id} onClick={() => select(item)}>
          <FileText />
          <span>
            <strong>{sourceName(item.title)}</strong>
            <small>
              {item.filename ?? "Text note"} · {plural(item.page_count, "page")} ·{" "}
              {plural(item.occurrences, "passage")} · v{item.version}
            </small>
          </span>
          <span className="vs-number">#{offset + i + 1}</span>
          <ChevronRight />
        </button>
      ))}
      <Pager offset={offset} total={data.total} change={change} />
    </div>
  );
}
