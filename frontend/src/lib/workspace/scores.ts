import { rankings, type Hit, type Ranking, type Results } from "./contracts";

export const units = { bm25: "BM25", cosine: "cosine", hybrid: "hybrid" };
export const near = (a: number, b: number) =>
  Number.isFinite(a) &&
  Number.isFinite(b) &&
  Math.abs(a - b) <= 1e-9 * (1 + Math.max(Math.abs(a), Math.abs(b)));
export const identity = (h: Hit) => h.evidence.occurrence_id;
export function findHit(r: Results, key: string) {
  return Object.values(r.rankings)
    .flat()
    .find((h) => identity(h) === key);
}

// Optional diagnostics fail independently from the search and versioned citation.
export function details(r: Results, h: Hit, method: Ranking) {
  const e = h.explanation,
    n = r.corpus_size;
  if (!e || !n || h.rank > n || e[`${method}_rank`] !== h.rank) return;
  for (const name of rankings) {
    const pos = e[`${name}_rank`];
    const list = r.rankings[name];
    if (pos !== null && pos > n) return;
    if (!list) continue;
    const peer = list.find((row) => identity(row) === identity(h));
    if (peer && (peer.rank !== pos || JSON.stringify(e) !== JSON.stringify(peer.explanation)))
      return;
    if (!peer && pos !== null && pos <= list.length) return;
  }
  const mixed = r.mode === "compare" || r.mode === "hybrid";
  const { bm25, cosine, matches, length } = e;
  const { average_length: avg, b, k1, alpha } = r;
  if (r.mode !== "lexical" && (!r.model_revision || cosine === null || !e.semantic_rank)) return;
  if (r.mode !== "semantic") {
    if (
      !r.analyzer ||
      !k1 ||
      b == null ||
      avg == null ||
      bm25 === null ||
      length === null ||
      !matches ||
      (e.lexical_rank === null) !== (bm25 === 0) ||
      new Set(matches.map((t) => t.term)).size !== matches.length ||
      matches.reduce((total, t) => total + t.tf, 0) > length ||
      (!avg && length)
    )
      return;
    let total = 0;
    for (const t of matches) {
      if (t.df > n || !avg) return;
      const idf = Math.log1p((n - t.df + 0.5) / (t.df + 0.5));
      const f = 1 - b + (b * length) / avg;
      if (!near(t.idf, idf) || !near(t.contribution, (idf * t.tf * (k1 + 1)) / (t.tf + k1 * f)))
        return;
      total += t.contribution;
    }
    if (!near(total, bm25)) return;
  }
  const component = [
    e.lexical_normalized,
    e.semantic_normalized,
    e.lexical_weighted,
    e.semantic_weighted,
    e.sum,
  ];
  if (!mixed) {
    if (component.some((v) => v !== null) || e.hybrid_rank !== null) return;
    if (
      r.mode === "semantic"
        ? matches !== null || length !== null || bm25 !== null || e.lexical_rank !== null
        : cosine !== null || e.semantic_rank !== null
    )
      return;
  } else {
    if (!r.normalization || alpha === null || bm25 === null || cosine === null) return;
    const { bm25: l, cosine: s } = r.normalization;
    if (
      l.min < 0 ||
      s.min < -1.00001 ||
      s.max > 1.00001 ||
      bm25 < l.min ||
      bm25 > l.max ||
      cosine < s.min ||
      cosine > s.max ||
      (e.lexical_rank === 1 && !near(l.max, bm25)) ||
      (e.semantic_rank === 1 && !near(s.max, cosine)) ||
      (alpha === 0
        ? e.hybrid_rank !== e.lexical_rank
        : alpha === 1
          ? e.hybrid_rank !== e.semantic_rank
          : !e.hybrid_rank)
    )
      return;
    const B = l.max ? bm25 / l.max : 0,
      S = s.constant ? 0 : (cosine - s.min) / (s.max - s.min);
    const left = (1 - alpha) * B,
      right = alpha * S;
    if (
      ![B, S, left, right, left + right].every(
        (v, i) => component[i] !== null && near(v, component[i]!),
      )
    )
      return;
  }
  for (const name of rankings) {
    const row = r.rankings[name]?.find((hit) => identity(hit) === identity(h));
    if (!row) continue;
    const expected = row.score_type === "hybrid" ? e.sum : e[row.score_type];
    if (expected === null || !near(expected, row.score)) return;
  }
  return e;
}

export function blend(r: Results, h: Hit) {
  const e = details(
    r,
    h,
    r.rankings.semantic?.includes(h)
      ? "semantic"
      : r.rankings.lexical?.includes(h)
        ? "lexical"
        : "hybrid",
  );
  if (!e || r.alpha === null) return;
  const score = r.alpha === 0 ? e.bm25 : r.alpha === 1 ? e.cosine : e.sum;
  const unit = r.alpha === 0 ? "BM25" : r.alpha === 1 ? "cosine" : "hybrid";
  return { rank: e.hybrid_rank, score, unit, matched: e.matches?.length };
}
