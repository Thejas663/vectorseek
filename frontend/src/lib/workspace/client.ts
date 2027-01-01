import { z } from "zod";
import { apiUrl } from "@/lib/config";

const messages: Record<string, string> = {
  STALE_MAP: "This map belongs to an earlier collection or server session. Search again.",
  MAP_UNAVAILABLE: "The passage map could not be calculated. Your search is still available.",
  MAP_TOO_LARGE: "The map exceeded the response limit. Browse your search results instead.",
  OFFLINE: "Couldn’t reach the workspace. Check the local server and try again.",
  INVALID: "The API returned an unexpected response. Check the server version.",
  WORKSPACE_BUSY: "Another operation is still running. Wait a moment, then retry.",
  TOKENIZER_UNAVAILABLE: "The local tokenizer is missing. Run the model setup and restart the API.",
  MODEL_UNAVAILABLE: "The local model is unavailable. Check model setup or try Keyword.",
  STORAGE_UNAVAILABLE:
    "SQLite storage is unavailable. Check the database path and restart the server.",
  STORAGE_BUSY: "The database is busy. Wait for the other operation to finish.",
  SCHEMA_UNSUPPORTED: "This database needs a compatible server version.",
  INDEX_UNAVAILABLE: "Indexing failed. Your documents remain saved. Retry the search.",
  REVISION_CHANGED: "The collection changed during search. Refresh and search again.",
  INVALID_QUERY: "Shorten the question to fit the 256-token limit and include recognizable words.",
  STALE_CITATION: "The source has changed. Refresh and rerun the search.",
  STALE_VERSION: "Someone changed this document. Your draft is still here.",
  VERSION_REQUIRED: "A current document version is required. Refresh the document.",
  NOT_FOUND: "This item is no longer available. Refresh the collection.",
  QUOTA_EXCEEDED: "The collection is full. Remove a document or reduce the text.",
  NO_EXTRACTABLE_TEXT: "No readable text was found. Scanned pages may require OCR.",
  INVALID_PDF: "This PDF could not be read. Try a complete, unencrypted file.",
  ENCRYPTED_PDF: "Choose an unencrypted PDF.",
  PAGE_LIMIT_EXCEEDED: "Choose a PDF with 30 pages or fewer.",
  INVALID_TEXT_ENCODING: "Use a UTF-8 text or Markdown file.",
  EXTRACTED_TEXT_LIMIT_EXCEEDED: "Too much extracted text. Split the file into smaller documents.",
  UNSUPPORTED_FILE_TYPE: "Choose a valid PDF, UTF-8 TXT or Markdown file.",
  RESULT_TOO_LARGE: "Choose fewer results. The response is too large.",
  RESPONSE_LIMIT_EXCEEDED: "The preview is too large. Try a smaller document.",
  EXPANSION_LIMIT_EXCEEDED:
    "The PDF expands beyond the extraction limit. Split it into smaller files.",
  PASSAGE_LIMIT_EXCEEDED: "This document creates too many passages. Split it into smaller files.",
  INVALID_REQUEST: "Check your inputs and try again.",
  INVALID_DOCUMENT: "Check the title and include readable document text.",
  INVALID_TEXT: "Include readable text without control characters.",
  INVALID_FILENAME: "Use a simple filename without directory separators.",
  INVALID_METADATA: "Use a short, plain title and filename.",
  EMPTY_FILE: "This file is empty. Choose another file.",
  UNREADABLE_UPLOAD: "This file could not be read. Choose it again.",
  FILE_TOO_LARGE: "Choose a file up to 5 MiB.",
  REQUEST_TOO_LARGE: "The request is too large. Shorten the note or choose a smaller file.",
  TOO_LARGE: "The upload is too large. Use a smaller document.",
  VALIDATION: "Check your text, title and file format, then try again.",
  UNVERIFIED: "This passage could not be verified against its source. Refresh and search again.",
  ORIGIN_DENIED: "Open the web address printed by the workspace launcher.",
};
export class Problem extends Error {
  constructor(
    public code: string,
    public status = 0,
  ) {
    super(
      Object.hasOwn(messages, code)
        ? messages[code]
        : "The workspace could not complete this request. Try again.",
    );
  }
}
export const problem = (error: unknown) =>
  error instanceof Problem ? error : new Problem("OFFLINE");
export const segment = encodeURIComponent;
export const docPath = (id: string) => "documents/" + segment(id);
export const json = (data: unknown, method = "POST", etag?: string): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json", ...(etag ? { "If-Match": etag } : {}) },
  body: JSON.stringify(data),
});

const failure = z.object({ code: z.string() });
// The server has one slot. Superseded reads finish in the background, queued ones never start.
let tail: Promise<void> = Promise.resolve();
let queued = 0;
export function call<T>(
  path: string,
  schema: z.ZodType<T>,
  init: RequestInit = {},
  signal?: AbortSignal,
  safe = !init.method,
) {
  const run = async () => {
    for (let attempt = 0; ; attempt++) {
      signal?.throwIfAborted();
      let response: Response;
      try {
        response = await fetch(apiUrl + "/api/v1/" + path, {
          ...init,
          credentials: "omit",
          cache: "no-store",
          redirect: "error",
          referrerPolicy: "no-referrer",
          signal: AbortSignal.timeout(90000),
        });
      } catch {
        throw new Problem("OFFLINE");
      }
      const payload: unknown = await response.json().catch(() => null);
      signal?.throwIfAborted();
      if (!response.ok) {
        const code =
          failure.safeParse(payload).data?.code ??
          (response.status === 413
            ? "TOO_LARGE"
            : response.status === 422
              ? "VALIDATION"
              : "FAILED");
        const delay = Number(response.headers.get("Retry-After") ?? 1);
        if (
          safe &&
          response.status === 503 &&
          code === "WORKSPACE_BUSY" &&
          attempt < 2 &&
          Number.isFinite(delay) &&
          delay >= 0 &&
          delay <= 5
        ) {
          await new Promise((resolve) => setTimeout(resolve, Math.max(100, delay * 1000)));
          continue;
        }
        throw new Problem(code, response.status);
      }
      const parsed = schema.safeParse(payload);
      if (!parsed.success) throw new Problem("INVALID");
      return { data: parsed.data, etag: response.headers.get("etag") };
    }
  };
  if (queued >= 12) return Promise.reject(new Problem("WORKSPACE_BUSY", 503));
  queued++;
  const next = tail.then(run).finally(() => {
    queued--;
  });
  tail = next.then(
    () => {},
    () => {},
  );
  return next;
}
