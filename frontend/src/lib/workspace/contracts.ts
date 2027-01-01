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
  score_details: z.boolean().optional(),
  snapshot_id: id.nullish(),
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
export const evidenceSchema = z.object({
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
});
const term = z.object({
  term: id,
  tf: positive,
  df: positive,
  idf: z.number().positive(),
  contribution: z.number().positive(),
});
const part = z
  .number()
  .min(0)
  .max(1 + 1e-12)
  .nullable();
const cosine = z.number().min(-1.00001).max(1.00001);
const explanation = z.object({
  lexical_rank: positive.nullable(),
  semantic_rank: positive.nullable(),
  hybrid_rank: positive.nullable(),
  length: count.nullable(),
  matches: z.array(term).nullable(),
  bm25: z.number().nonnegative().nullable(),
  cosine: cosine.nullable(),
  lexical_normalized: part,
  semantic_normalized: part,
  lexical_weighted: part,
  semantic_weighted: part,
  sum: part,
});
const bounds = z
  .object({ min: z.number(), max: z.number(), constant: z.boolean() })
  .refine((b) => b.min <= b.max && b.constant === (b.min === b.max));
const hit = z.object({
  rank: positive,
  score: z.number().finite(),
  score_type: z.enum(["cosine", "bm25", "hybrid"]),
  evidence: evidenceSchema,
  explanation: explanation.nullish().catch(null),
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
  snapshot_id: id.nullish().catch(null),
  corpus_size: count.max(8192).nullish().catch(null),
  model_revision: id.nullish().catch(null),
  analyzer: id.nullish().catch(null),
  k1: z.number().positive().nullish().catch(null),
  b: z.number().min(0).max(1).nullish().catch(null),
  average_length: z.number().nonnegative().nullish().catch(null),
  normalization: z.object({ bm25: bounds, cosine: bounds }).nullish().catch(null),
  mode,
  index: z.enum(["bm25", "exact", "hnsw"]),
  alpha: z.number().nullable(),
  requested: positive.max(20),
  returned: z.record(z.string(), count),
  rankings: z.record(z.string(), z.array(hit)),
  warnings: z.array(z.string()),
});
export type Results = z.infer<typeof results>;
const xy = z.tuple([z.number().min(-2.001).max(2.001), z.number().min(-2.001).max(2.001)]);
const unit = z
  .number()
  .min(0)
  .max(1 + 1e-10);
export const projection = z.object({
  method: z.literal("pca"),
  dimensions: z.literal(384),
  ...revision,
  snapshot_id: id,
  model_revision: id,
  count: positive.max(8192),
  displayed: positive.max(256),
  sampled: z.boolean(),
  query_xy: xy,
  variance: z.tuple([unit, unit]),
  retained: unit,
  points: z
    .array(
      z.object({
        occurrence_id: id,
        document_id: id,
        title: id,
        version: positive,
        page_number: positive,
        source_start: count,
        xy,
        cosine,
        semantic_rank: positive,
      }),
    )
    .max(256),
});
export type Projection = z.infer<typeof projection>;
export type MapPoint = Projection["points"][number];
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
