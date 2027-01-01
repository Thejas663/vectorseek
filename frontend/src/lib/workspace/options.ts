import { request, type Mode, type RequestOptions } from "./contracts";

export type Draft = {
  query: string;
  mode: Mode;
  limit: number;
  weight: number;
  graph: boolean;
  breadth: string;
};
export const defaults: Draft = {
  query: "",
  mode: "semantic",
  limit: 3,
  weight: 0.5,
  graph: false,
  breadth: "",
};
export function restore(r: RequestOptions): Draft {
  return {
    query: r.query,
    mode: r.mode,
    limit: r.top_k,
    weight: r.alpha ?? 0.5,
    graph: r.index === "hnsw",
    breadth: r.ef_search?.toString() ?? "",
  };
}
export function options(d: Draft, save: boolean, explain = false) {
  const graph = d.mode === "semantic" && d.graph;
  return request.safeParse({
    query: d.query,
    mode: d.mode,
    top_k: d.limit,
    explain,
    save_history: save,
    ...(graph ? { index: "hnsw", ...(d.breadth ? { ef_search: Number(d.breadth) } : {}) } : {}),
    ...(d.mode === "compare" || d.mode === "hybrid" ? { alpha: d.weight } : {}),
  });
}
