import { expect, test, type Page, type Route } from "@playwright/test";
import {
  results,
  consistent,
  projection,
  type RequestOptions,
} from "../src/lib/workspace/contracts";
import { details } from "../src/lib/workspace/scores";
import { layout, compatible } from "../src/lib/workspace/geometry";

const stamp = { collection_revision: 1, snapshot_id: "current", model_revision: "model" };
const ready = { lexical: true, semantic: true, hybrid: true, compare: true, hnsw: false };
const status = {
  ...stamp,
  ready,
  enabled: true,
  score_details: true,
  indexed_revision: 1,
  documents: 2,
  characters: 8,
  occurrences: 2,
  history: 0,
};
const pageInfo = {
  number: 1,
  page_id: "page",
  page_text_revision: "txt",
  characters: 4,
  occurrences: 1,
};
function source(id: string) {
  return {
    document_id: id,
    occurrence_id: "o" + id,
    passage_id: id,
    page_number: 1,
    title: "Note " + id,
    version: 1,
    file_revision: "file" + id,
    source_start: 0,
    source_end: 4,
    filename: null,
    child_id: null,
    excerpt: "Pear",
    ...pageInfo,
  };
}
const base = {
  ...stamp,
  mode: "semantic",
  corpus_size: 2,
  index: "exact",
  requested: 1,
  warnings: [],
  alpha: null,
};
const empty = {
  lexical_normalized: null,
  semantic_normalized: null,
  lexical_weighted: null,
  semantic_weighted: null,
  sum: null,
};
const semantic = {
  ...empty,
  lexical_rank: null,
  semantic_rank: 1,
  hybrid_rank: null,
  bm25: null,
  cosine: -0.25,
  matches: null,
  length: null,
};
const hit = {
  score_type: "cosine",
  score: -0.25,
  rank: 1,
  explanation: semantic,
  evidence: source("a"),
};
const one = { ...base, returned: { semantic: 1 }, rankings: { semantic: [hit] } };
const map = {
  ...stamp,
  method: "pca",
  dimensions: 384,
  count: 2,
  displayed: 2,
  sampled: false,
  query_xy: [0, 0],
  variance: [0, 0],
  retained: 0,
  points: ["a", "b"].map((id, i) => ({
    ...source(id),
    semantic_rank: i + 1,
    cosine: -0.25,
    xy: [0, 0],
  })),
};

function compare(alpha: number) {
  const bm25 = Math.log(1.2);
  const explanation = {
    ...semantic,
    lexical_rank: 1,
    hybrid_rank: 1,
    bm25,
    length: 1,
    matches: [{ term: "pear", tf: 1, df: 2, idf: bm25, contribution: bm25 }],
    lexical_normalized: 1,
    semantic_normalized: 0,
    lexical_weighted: 1 - alpha,
    semantic_weighted: 0,
    sum: 1 - alpha,
  };
  const row = { ...hit, explanation };
  const lexical = { ...row, score_type: "bm25", score: bm25 };
  const hybrid =
    alpha === 0 ? lexical : alpha === 1 ? row : { ...row, score: 1 - alpha, score_type: "hybrid" };
  return {
    ...base,
    mode: "compare",
    alpha,
    analyzer: "terms",
    k1: 1.2,
    b: 0.75,
    average_length: 1,
    normalization: {
      bm25: { min: bm25, max: bm25, constant: true },
      cosine: { min: -0.25, max: -0.25, constant: true },
    },
    returned: { semantic: 1, lexical: 1, hybrid: 1 },
    rankings: { semantic: [row], lexical: [lexical], hybrid: [hybrid] },
  };
}
const send = (r: Route, json: unknown, status = 200) =>
  r.fulfill({
    status,
    json,
    headers: { "Retry-After": "0", "Access-Control-Expose-Headers": "Retry-After" },
  });
const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });
const submit = (page: Page) => page.locator("#question").press("Enter");
async function setup(page: Page) {
  const posted: RequestOptions[] = [];
  await page.route("**/api/v1/**", (r) => {
    const path = new URL(r.request().url()).pathname.slice("/api/v1/".length);
    if (path === "workspace/status") return send(r, status);
    if (path === "search") {
      const v = r.request().postDataJSON();
      posted.push(v);
      return send(r, v.mode === "compare" ? compare(v.alpha) : one);
    }
    if (path === "workspace/projection") return send(r, map);
    if (path === "workspace/occurrence") return send(r, source("b"));
    if (path.startsWith("documents/")) {
      const id = path.split("/")[1];
      const doc = {
        ...source(id),
        id,
        kind: "text",
        page_count: 1,
        collection_revision: 1,
        config: { max_chunk_chars: 400, overlap_chars: 20 },
        pages: [pageInfo],
        warnings: [],
        text: "Pear",
      };
      return send(r, doc);
    }
    throw Error(path);
  });
  await page.goto("/workspace");
  await page.locator("#question").fill("pear pear");
  await page.getByLabel("Results per method").selectOption("1");
  return posted;
}
test("Compare distinguishes the raw endpoints from a normalized sum and retains the selected row", async ({
  page,
}) => {
  const posted = await setup(page);
  await button(page, "Compare").click();
  await submit(page);
  await page.locator(".vs-comparison button").last().click();
  await button(page, "Why this result?").click();
  await expect(page.locator(".vi-bar i").first()).toHaveCSS("width", /px$/);
  expect(
    await page
      .locator(".vi-bar")
      .evaluate(
        (b) => b.children[0].getBoundingClientRect().width / b.getBoundingClientRect().width,
      ),
  ).toBeCloseTo(0.5, 2);
  await page.locator(".vi-math summary").first().click();
  await expect(page.locator(".vi-math")).toContainText("all cosines are equal");
  for (const [value, text] of [
    ["0.4", "0.600000 hybrid"],
    ["0", "0.182322 BM25"],
    ["1", "-0.250000 cosine"],
  ]) {
    const n = posted.length;
    await page.getByRole("slider").fill(value);
    await expect(page.getByText(/Applied weight/)).toBeVisible();
    expect(posted).toHaveLength(n);
    await submit(page);
    await expect(page.locator(".vi-sub")).toContainText(text);
    await expect(page.locator(".vi-runner")).toContainText("At ");
    await expect(page.locator(".vi-bar")).toHaveCount(value === "0.4" ? 1 : 0);
  }
  expect(posted.map((r) => r.alpha)).toEqual([0.5, 0.4, 0, 1]);
  expect(posted.every((r) => r.explain && !r.save_history)).toBe(true);
});
test("full rank beyond k differs from no lexical rank", async ({ page }) => {
  await setup(page);
  const data = compare(0.5);
  const keyword = data.rankings.lexical[0];
  data.rankings.lexical = [{ ...keyword, evidence: source("b") }];
  data.rankings.semantic[0].explanation.lexical_rank = 2;
  await page.route("**/search", (r) => send(r, data));
  await button(page, "Compare").click();
  await submit(page);
  const tab = page.locator(".vs-comparison button").first();
  await expect(tab).toContainText("#2");
  await tab.click();
  await expect(page.getByText(/outside this list/)).toBeVisible();
  const missing = compare(0.5);
  const e = missing.rankings.semantic[0].explanation;
  Object.assign(e, {
    lexical_rank: null,
    bm25: 0,
    matches: [],
    lexical_normalized: 0,
    lexical_weighted: 0,
    sum: 0,
  });
  missing.rankings.hybrid[0].score = 0;
  missing.normalization.bm25 = { min: 0, max: 0, constant: true };
  missing.rankings.lexical = [];
  missing.returned.lexical = 0;
  await page.route("**/search", (r) => send(r, missing));
  await submit(page);
  await expect(tab).toContainText("Unranked");
  await button(page, "Why this result?").click();
  await expect(page.locator(".vi-finding")).toContainText("no keyword matches");
});
test("missing, malformed and inconsistent optional diagnostics never remove verified evidence", async ({
  page,
}) => {
  await setup(page);
  await button(page, "Compare").click();
  for (const bad of [
    undefined,
    { sum: "0.5" },
    { matches: [] },
    { sum: 0.7 },
    { lexical_rank: 3 },
    { lexical_weighted: 0.9 },
    { cosine: null },
  ]) {
    const data = compare(0.5);
    for (const rows of Object.values(data.rankings))
      Object.assign(rows[0], { explanation: bad ? { ...rows[0].explanation, ...bad } : undefined });
    await page.route("**/search", (r) => send(r, data), { times: 1 });
    await submit(page);
    await expect(page.locator("mark")).toBeVisible();
    await button(page, "Why this result?").click();
    await expect(page.getByText("Score details unavailable")).toBeVisible();
    await expect(page.locator(".vi-bar")).toHaveCount(0);
    await button(page, "Source").click();
    await expect(button(page, "Copy citation")).toBeEnabled();
  }
  await button(page, "Why this result?").click();
  await button(page, "Rerun without saving").click();
  await expect(page.locator("mark")).toBeVisible();
  await button(page, "Why this result?").click();
  await expect(page.locator(".vi-bar")).toBeVisible();
});
test("a rejected enriched request needs explicit lean recovery without saving", async ({
  page,
}) => {
  const posted = await setup(page);
  await page.route("**/search", (r) => send(r, { code: "RESULT_TOO_LARGE" }, 413), { times: 1 });
  await submit(page);
  await expect(button(page, "Retry without score details")).toBeVisible();
  expect(posted).toHaveLength(0);
  await button(page, "Retry without score details").click();
  await expect(page.locator("mark")).toBeVisible();
  expect(posted).toMatchObject([{ explain: false, save_history: false }]);
});
test("keyboard map navigation handles coincident copies, draft edits and focus return", async ({
  page,
}) => {
  const posted = await setup(page);
  const requests: string[] = [];
  page.on("request", (r) => {
    if (r.url().endsWith("/projection")) requests.push(r.postDataJSON().query);
  });
  await submit(page);
  await button(page, "Why this result?").click();
  await expect(page.locator(".vi-finding")).toContainText("-0.250000");
  await page.locator("#question").fill("new draft");
  const open = button(page, "Passage map");
  await open.focus();
  await page.keyboard.press("Enter");
  const back = button(page, "Back to results");
  await expect(back).toBeFocused();
  await expect(page.locator(".vi-point")).toHaveCount(1);
  const rows = page.locator(".vi-neighbor");
  await page.keyboard.press("Tab");
  await page.keyboard.press("Tab");
  await expect(rows.first()).toBeFocused();
  await page.keyboard.press("ArrowDown");
  await expect(rows.last()).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(page.locator(".vi-map .vs-reader h2")).toHaveText("Note b");
  await expect(page.locator(".vi-map mark")).toHaveText("Pear");
  await page.keyboard.press("Escape");
  await expect(open).toBeFocused();
  await expect(page.locator(".vi-explain")).toBeVisible();
  await open.click();
  await expect(rows.last()).toBeVisible();
  expect(requests).toEqual(["pear pear"]);
  expect(posted).toHaveLength(1);
});
test("offline, busy and malformed projection responses recover without another search", async ({
  page,
}) => {
  const posted = await setup(page);
  let n = 0;
  await page.route("**/projection", (r) => {
    n++;
    if (n === 1) return r.abort();
    if (n <= 4) return send(r, { code: "WORKSPACE_BUSY" }, 503);
    if (n === 5) return send(r, { ...map, snapshot_id: "foreign" });
    return send(r, map);
  });
  await submit(page);
  await button(page, "Passage map").click();
  const retry = button(page, "Retry map");
  await retry.click();
  await expect(page.getByText(/Another operation/)).toBeVisible();
  expect(n).toBe(4);
  await retry.click();
  await expect(page.getByText(/unexpected response/)).toBeVisible();
  await retry.click();
  await expect(page.locator(".vi-plot")).toBeVisible();
  expect(posted).toHaveLength(1);
});
test("a delayed lookup cannot replace a later selection, and stale maps drop copy actions", async ({
  page,
}) => {
  await setup(page);
  let release!: () => void;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route(
    "**/occurrence",
    async (r) => {
      await gate;
      await send(r, source("b"));
    },
    { times: 1 },
  );
  await submit(page);
  await button(page, "Passage map").click();
  const rows = page.locator(".vi-neighbor");
  await expect(page.locator(".vi-map mark")).toBeVisible();
  const lookup = page.waitForRequest("**/occurrence");
  await rows.last().click();
  await lookup;
  await rows.first().click();
  release();
  await expect(page.locator(".vi-map mark")).toBeVisible();
  await expect(page.locator(".vi-map .vs-reader h2")).toHaveText("Note a");
  await page.route("**/occurrence", (r) => send(r, { code: "STALE_MAP" }, 409));
  await rows.last().click();
  await expect(page.getByText(/earlier collection/)).toBeVisible();
  await expect(page.locator("mark,.copy,.vi-map")).toHaveCount(0);
});
test("invalid units, non-finite diagnostics, zero average length and common plot scale", () => {
  const parsed = results.parse(one);
  expect(
    consistent(parsed, {
      query: "pear",
      mode: "semantic",
      index: "exact",
      top_k: 1,
      save_history: false,
      explain: true,
    }),
  ).toBe(true);
  parsed.rankings.semantic[0].score_type = "bm25";
  expect(
    consistent(parsed, {
      query: "pear",
      mode: "semantic",
      index: "exact",
      top_k: 1,
      save_history: false,
      explain: true,
    }),
  ).toBe(false);
  const bad = results.parse({
    ...one,
    rankings: { semantic: [{ ...hit, explanation: { ...semantic, cosine: NaN } }] },
  });
  expect(details(bad, bad.rankings.semantic[0], "semantic")).toBeUndefined();
  const zero = results.parse(compare(0.5));
  zero.average_length = 0;
  expect(details(zero, zero.rankings.semantic[0], "semantic")).toBeUndefined();
  const p = projection.parse(map);
  expect(compatible(p, results.parse(one))).toBe(true);
  p.points[1].xy = [0.2, 0.2];
  p.query_xy = [1, 1];
  for (const width of [260, 640]) {
    const plot = layout(p, width, 300),
      [a, b] = plot.groups;
    expect(b.x - a.x).toBeCloseTo(a.y - b.y, 8);
    expect(plot.query.x).toBeLessThan(width - 25);
    expect(plot.query.y).toBeGreaterThan(25);
  }
});

test("reopening during a slow projection shares one operation and a new run drops it", async ({
  page,
}) => {
  await setup(page);
  let calls = 0;
  let release!: () => void;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route("**/projection", async (route) => {
    if (++calls === 1) await gate;
    await send(route, map);
  });
  await submit(page);
  const open = button(page, "Passage map");
  const request = page.waitForRequest("**/projection");
  await open.click();
  await request;
  await page.keyboard.press("Escape");
  await open.click();
  release();
  await expect(page.locator(".vi-plot")).toBeVisible();
  expect(calls).toBe(1);
  await page.keyboard.press("Escape");
  await page.locator("#question").fill("new question");
  await submit(page);
  await open.click();
  await expect(page.locator(".vi-plot")).toBeVisible();
  expect(calls).toBe(2);
});
