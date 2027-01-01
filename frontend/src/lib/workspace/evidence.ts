import type { Evidence, Page } from "./contracts";

export function splitEvidence(text: string, start: number, end: number, excerpt: string) {
  const points = Array.from(text);
  if (
    !Number.isSafeInteger(start) ||
    !Number.isSafeInteger(end) ||
    start < 0 ||
    end <= start ||
    end > points.length
  )
    return null;
  const match = points.slice(start, end).join("");
  if (match !== excerpt) return null;
  return { before: points.slice(0, start).join(""), match, after: points.slice(end).join("") };
}

export function verify(page: Page, e: Evidence) {
  if (
    page.document_id !== e.document_id ||
    page.version !== e.version ||
    page.file_revision !== e.file_revision ||
    page.page_id !== e.page_id ||
    page.page_text_revision !== e.page_text_revision ||
    page.number !== e.page_number
  )
    return null;
  return splitEvidence(page.text, e.source_start, e.source_end, e.excerpt);
}

export function citation(e: Evidence) {
  return (
    e.excerpt +
    "\n\n— " +
    e.title +
    (e.filename && e.filename !== e.title ? " (" + e.filename + ")" : "") +
    " · Page " +
    e.page_number +
    " · Version " +
    e.version +
    " · [" +
    e.source_start +
    ", " +
    e.source_end +
    ")"
  );
}
