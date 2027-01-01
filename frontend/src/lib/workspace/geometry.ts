import type { MapPoint, Projection, Results } from "./contracts";
import { details, identity, near } from "./scores";
import { rankings } from "./contracts";

export function compatible(map: Projection, r: Results) {
  if (
    map.collection_revision !== r.collection_revision ||
    map.snapshot_id !== r.snapshot_id ||
    map.model_revision !== r.model_revision ||
    map.count !== r.corpus_size ||
    map.displayed !== map.points.length ||
    map.displayed !== Math.min(map.count, 256) ||
    map.sampled !== map.count > map.displayed ||
    map.variance[1] > map.variance[0] + 1e-10 ||
    !near(map.variance[0] + map.variance[1], map.retained) ||
    map.points[0]?.semantic_rank !== 1
  )
    return false;
  const lookup = new Map<string, MapPoint>();
  for (const [i, p] of map.points.entries()) {
    const last = map.points[i - 1];
    if (
      lookup.has(p.occurrence_id) ||
      p.semantic_rank > map.count ||
      (last && (p.semantic_rank <= last.semantic_rank || p.cosine > last.cosine))
    )
      return false;
    lookup.set(p.occurrence_id, p);
  }
  return rankings.every(
    (method) =>
      !r.rankings[method] ||
      r.rankings[method].every((h) => {
        const p = lookup.get(identity(h)),
          e = h.evidence;
        const score = details(r, h, method);
        return (
          p &&
          p.document_id === e.document_id &&
          p.version === e.version &&
          p.page_number === e.page_number &&
          p.source_start === e.source_start &&
          p.title === e.title &&
          (!score ||
            (p.semantic_rank === score.semantic_rank &&
              score.cosine !== null &&
              near(p.cosine, score.cosine))) &&
          (method !== "semantic" || (p.semantic_rank === h.rank && near(p.cosine, h.score)))
        );
      }),
  );
}

export function layout(map: Projection, width: number, height: number) {
  const xy = [map.query_xy, ...map.points.map((p) => p.xy)];
  const xs = xy.map((p) => p[0]),
    ys = xy.map((p) => p[1]);
  const left = Math.min(...xs),
    right = Math.max(...xs),
    bottom = Math.min(...ys),
    top = Math.max(...ys);
  const scale = Math.min(
    (width - 62) / (right - left || 1e-12),
    (height - 66) / (top - bottom || 1e-12),
  );
  function screen([x, y]: number[]) {
    return {
      x: width / 2 + (x - (left + right) / 2) * scale,
      y: height / 2 - (y - (bottom + top) / 2) * scale,
    };
  }
  const clusters = new Map<string, { x: number; y: number; points: MapPoint[] }>();
  for (const point of map.points) {
    const key = point.xy.join(",");
    const group = clusters.get(key) ?? { ...screen(point.xy), points: [] };
    group.points.push(point);
    clusters.set(key, group);
  }
  return {
    query: screen(map.query_xy),
    origin: screen([0, 0]),
    groups: [...clusters.values()],
    scale,
  };
}

type Location = { x: number; y: number };
export function placeLabels(
  width: number,
  height: number,
  points: Location[],
  labels: (Location & { text: string })[],
) {
  const occupied = points.map((p) => ({ x: p.x - 12, y: p.y - 12, w: 24, h: 24 }));
  return labels.flatMap(({ x, y, text }) => {
    const w = text.length * 6.6 + 14,
      h = 21;
    for (const [dx, dy] of [
      [15, -11],
      [-15 - w, -11],
      [-w / 2, -36],
      [-w / 2, 15],
      [12, 13],
      [-12 - w, 13],
      [10, -35],
      [-10 - w, -35],
      [-w / 2, -56],
      [-w / 2, 35],
      [5, 32],
      [-w - 5, 32],
      [-w - 5, -52],
      [5, -52],
    ]) {
      const box = { x: x + dx, y: y + dy, w, h };
      if (box.x < 3 || box.y < 3 || box.x + w > width - 3 || box.y + h > height - 3) continue;
      if (
        occupied.some(
          (b) => box.x < b.x + b.w && box.x + w > b.x && box.y < b.y + b.h && box.y + h > b.y,
        )
      )
        continue;
      occupied.push(box);
      return [{ ...box, text }];
    }
    // A crowded plot retains the permanent text key below it, never displaced points.
    return [];
  });
}
