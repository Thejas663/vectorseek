import { z } from "zod";

const id = z.string().min(1);
const count = z.int().nonnegative();
const positive = z.int().positive();
export const methods = {
  semantic: "Meaning",
  lexical: "Keyword",
  hybrid: "Hybrid",
  compare: "Compare",
};
export type Mode = keyof typeof methods;
export type Ranking = Exclude<Mode, "compare">;
export const rankings: Ranking[] = ["lexical", "semantic", "hybrid"];
const mode = z.enum(["semantic", "lexical", "hybrid", "compare"]);
const status = z.object({
  enabled: z.literal(true),
  collection_revision: count,
  indexed_revision: count.nullable(),
  documents: count,
  characters: count,
  occurrences: count,
  history: count,
  ready: z.object({
    semantic: z.boolean(),
    lexical: z.boolean(),
    hybrid: z.boolean(),
    compare: z.boolean(),
    hnsw: z.boolean(),
  }),
});
export const workspaceStatus = z.union([z.object({ enabled: z.literal(false) }), status]);
export type Status = z.infer<typeof status>;
const revision = { collection_revision: count };
const source = {
  document_id: id,
  version: positive,
  file_revision: id,
  page_id: id,
  page_text_revision: id,
};
const pageInfo = {
  number: positive,
  page_id: id,
  page_text_revision: id,
  characters: count,
  occurrences: count,
};
export const pageSchema = z.object({ ...source, ...pageInfo, text: z.string() });
export type Page = z.infer<typeof pageSchema>;
const identity = { id, version: positive };
const summary = z.object({
  ...identity,
  title: id,
  filename: id.nullable(),
  kind: z.enum(["txt", "markdown", "text", "pdf"]),
  file_revision: id,
  characters: count,
  occurrences: count,
  page_count: positive,
});
export const documents = z.object({ ...revision, total: count, items: z.array(summary) });
export type Summary = z.infer<typeof summary>;
export const detail = summary
  .extend({
    ...revision,
    config: z.object({ max_chunk_chars: positive, overlap_chars: count }),
    pages: z.array(z.object(pageInfo)),
    warnings: z.array(z.object({ page_number: positive, code: id, message: id })),
  })
  .refine(
    (doc) => doc.pages.length === doc.page_count && doc.pages.every((p, i) => p.number === i + 1),
  );
export type Detail = z.infer<typeof detail>;
export const mutation = z.object({ ...identity, ...revision, deleted: z.boolean() });
export const removed = z.object({ removed: count });
export const textPreview = z.object({ passage_count: count });
export const filePreview = z.object({
  passage_count: count,
  page_count: positive,
  warnings: z.array(z.object({ page_number: positive, code: id })),
});
const hit = z.object({
  rank: positive,
  score: z.number().finite(),
  score_type: z.enum(["cosine", "bm25", "hybrid"]),
  evidence: z.object({
    ...source,
    title: id,
    filename: id.nullable(),
    page_number: positive,
    occurrence_id: id,
    passage_id: id,
    child_id: id.nullable(),
    source_start: z.int(),
    source_end: z.int(),
    excerpt: id,
  }),
});
export type Hit = z.infer<typeof hit>;
export type Evidence = Hit["evidence"];
export const request = z
  .object({
    query: id.refine((s) => !!s.trim() && Array.from(s).length <= 4096),
    mode,
    top_k: positive.max(20),
    index: z.enum(["exact", "hnsw"]).default("exact"),
    alpha: z.number().min(0).max(1).nullish(),
    ef_search: positive.max(8192).nullish(),
    save_history: z.boolean(),
    explain: z.boolean(),
  })
  .refine(
    (r) =>
      (r.index !== "hnsw" || r.mode === "semantic") &&
      (r.ef_search == null || r.index === "hnsw") &&
      (r.alpha == null || r.mode === "hybrid" || r.mode === "compare"),
  );
export type RequestOptions = z.infer<typeof request>;
export const results = z.object({
  ...revision,
  mode,
  index: z.enum(["bm25", "exact", "hnsw"]),
  alpha: z.number().nullable(),
  requested: positive.max(20),
  returned: z.record(z.string(), count),
  rankings: z.record(z.string(), z.array(hit)),
  warnings: z.array(z.string()),
});
export type Results = z.infer<typeof results>;
export function consistent(data: Results, r: RequestOptions) {
  const names = r.mode === "compare" ? rankings : [r.mode];
  if (
    data.mode !== r.mode ||
    data.requested !== r.top_k ||
    data.index !== (r.mode === "lexical" ? "bm25" : r.index) ||
    data.alpha !== (r.alpha ?? null) ||
    Object.keys(data.rankings).length !== names.length ||
    Object.keys(data.returned).length !== names.length
  )
    return false;
  const seen = new Map<string, string>();
  return names.every((name) => {
    const rows = data.rankings[name];
    const unit =
      name === "lexical"
        ? "bm25"
        : name === "semantic"
          ? "cosine"
          : r.alpha === 0
            ? "bm25"
            : r.alpha === 1
              ? "cosine"
              : "hybrid";
    return (
      rows &&
      rows.length === data.returned[name] &&
      rows.length <= r.top_k &&
      new Set(rows.map((h) => h.evidence.occurrence_id)).size === rows.length &&
      rows.every((h, i) => {
        const key = h.evidence.occurrence_id,
          value = JSON.stringify(h.evidence);
        if (seen.has(key) && seen.get(key) !== value) return false;
        seen.set(key, value);
        return h.rank === i + 1 && h.score_type === unit;
      })
    );
  });
}
export const historySchema = z.object({
  total: count,
  items: z.array(
    z.object({
      id: positive,
      created_at: id.refine((v) => Number.isFinite(Date.parse(v))),
      ...revision,
      request,
    }),
  ),
});
export type Entry = z.infer<typeof historySchema>["items"][number];
