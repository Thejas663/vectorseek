import { expect, test, type Page, type Route } from "@playwright/test";
import { splitEvidence, verify } from "../src/lib/workspace/evidence";
import { options, defaults } from "../src/lib/workspace/options";

const status = {
  enabled: true,
  collection_revision: 7,
  indexed_revision: null,
  documents: 2,
  characters: 120,
  occurrences: 2,
  history: 0,
  ready: { semantic: false, lexical: false, compare: false, hybrid: false, hnsw: false },
};
const title = "<img src=x onerror=alert(1)>",
  filename = "practice.md";
const excerpt = "**first**\r\nCafe\u0301 🏏",
  prefix = "\ufeff🏏\r\n" + excerpt + "\r\n",
  text = prefix + excerpt + "!\r\n";
const start = Array.from(prefix).length,
  end = start + Array.from(excerpt).length;
const identity = {
  document_id: "a",
  version: 3,
  file_revision: "f",
  page_id: "p",
  page_text_revision: "t",
};
const pageInfo = {
  page_id: "p",
  page_text_revision: "t",
  number: 1,
  characters: Array.from(text).length,
  occurrences: 1,
};
const source = { ...identity, ...pageInfo, text };
const detail = {
  ...identity,
  ...pageInfo,
  id: "a",
  collection_revision: 7,
  title,
  filename,
  kind: "markdown",
  config: { max_chunk_chars: 400, overlap_chars: 20 },
  pages: [pageInfo],
  page_count: 1,
  warnings: [],
};
const evidence = {
  ...identity,
  title,
  filename,
  excerpt,
  source_start: start,
  source_end: end,
  page_number: 1,
  occurrence_id: "o1",
  passage_id: "passage",
  child_id: null,
};
const hit = { rank: 1, score: -0.254, score_type: "cosine", evidence };
const results = {
  collection_revision: 7,
  mode: "semantic",
  index: "exact",
  alpha: null,
  requested: 3,
  returned: { semantic: 1 },
  rankings: { semantic: [hit] },
  warnings: [],
};
const lexical = {
  ...results,
  mode: "lexical",
  index: "bm25",
  returned: { lexical: 0 },
  rankings: { lexical: [] },
};
const query = "private drill";
const request = {
  query,
  mode: "semantic",
  top_k: 3,
  index: "exact",
  save_history: false,
  explain: false,
};
const button = (page: Page, name: string) => page.getByRole("button", { name, exact: true });
const answer = (route: Route, json: unknown, code = 200) =>
  route.fulfill({
    json,
    status: code,
    headers: {
      "Access-Control-Expose-Headers": "etag,retry-after",
      ETag: '"3"',
      "Retry-After": "0",
    },
  });
async function open(page: Page) {
  await page.route("**/api/v1/**", (route) => {
    const path = new URL(route.request().url()).pathname.slice("/api/v1/".length);
    switch (path) {
      case "workspace/status":
        return answer(route, status);
      case "search":
        return answer(route, results);
      case "documents/a":
        return answer(route, detail);
      case "documents/a/pages/1":
        return answer(route, source);
      case "documents":
        return answer(route, { collection_revision: 7, total: 1, items: [detail] });
      default:
        throw new Error("Unexpected route " + path);
    }
  });
}
async function ready(page: Page) {
  await page.goto("/workspace");
  await page.locator("#question").fill(query);
}
const submit = (page: Page) => page.locator("#question").press("Enter");
function gate() {
  let release!: () => void;
  const wait = new Promise<void>((r) => (release = r));
  return { wait, release };
}
test.beforeEach(async ({ page }) => open(page));

test("code points preserve the second occurrence and reject every inconsistent identity", () => {
  expect(verify(source, evidence)).toEqual({ before: prefix, match: excerpt, after: "!\r\n" });
  for (const field of Object.keys(identity).concat("number"))
    expect(verify({ ...source, [field]: "different" }, evidence)).toBeNull();
  for (const [a, b] of [
    [-1, end],
    [start, 999],
    [start, start],
    [end, start],
    [1.1, end],
    [NaN, Infinity],
    [start + 1, end + 1],
  ])
    expect(splitEvidence(text, a, b, excerpt)).toBeNull();
  expect(splitEvidence(text, start, end, excerpt.normalize("NFC"))).toBeNull();
});

test("validates query length and restricts HNSW and weights to compatible modes", () => {
  const draft = { ...defaults, query: "🏏".repeat(4096), graph: true, breadth: "8192" };
  expect(options(draft, false).success).toBe(true);
  for (const breadth of ["0", "8193", "1.5"])
    expect(options({ ...draft, breadth }, false).success).toBe(false);
  expect(options({ ...draft, query: draft.query + "a" }, false).success).toBe(false);
  for (const mode of ["lexical", "compare", "hybrid"] as const) {
    const parsed = options({ ...draft, mode }, false);
    expect(parsed.data).toEqual({
      ...request,
      query: draft.query,
      mode,
      ...(mode === "lexical" ? {} : { alpha: 0.5 }),
    });
  }
});

test("gates all operations on status and distinguishes preview, offline and invalid JSON", async ({
  page,
}) => {
  const seen: string[] = [];
  page.on("request", (req) => {
    if (req.url().includes("/api/v1/")) seen.push(new URL(req.url()).pathname);
  });
  await page.route("**/workspace/status", (r) => answer(r, { enabled: false }));
  await page.goto("/workspace?demo=true");
  await expect(page.getByText("Preview mode")).toBeVisible();
  await expect(page.getByText("Temporary demo")).toHaveCount(0);
  await page.route("**/workspace/status", (r) => r.abort("connectionrefused"));
  await page.reload();
  await expect(page.locator(".vs").getByRole("alert")).toContainText("reach");
  await page.route("**/workspace/status", (r) => r.fulfill({ body: "bad json" }));
  await button(page, "Retry connection").click();
  await expect(page.locator(".vs").getByRole("alert")).toContainText("unexpected response");
  await page.route("**/workspace/status", (r) => answer(r, status));
  await button(page, "Retry connection").click();
  await expect(page.locator("#question")).toBeVisible();
  expect(new Set(seen)).toEqual(new Set(["/api/v1/workspace/status"]));
});

test("delayed cold search is intentional, single-flight and labelled after a draft change", async ({
  page,
}) => {
  const posted: unknown[] = [],
    gateFirst = gate();
  await page.route("**/search", async (r) => {
    posted.push(r.request().postDataJSON());
    await gateFirst.wait;
    await answer(r, results);
  });
  await ready(page);
  const q = page.locator("#question");
  await q.dispatchEvent("keydown", { key: "Enter", isComposing: true });
  await q.dispatchEvent("keydown", { key: "Enter", repeat: true });
  await expect(
    page.getByRole("search").getByRole("button", { name: "Search", exact: true }),
  ).toBeEnabled();
  expect(posted).toHaveLength(0);
  await page.locator("form .vs-main").dblclick();
  await expect(page.getByRole("status")).toContainText("first search");
  await submit(page);
  await q.fill("edit in progress");
  gateFirst.release();
  await expect(page.locator("mark")).toBeVisible();
  expect(posted).toEqual([request]);
  await expect(page.getByText(/Showing previous Meaning/)).toContainText(query);
  await expect(page.getByRole("status")).toHaveText("Meaning 1 result");
  await expect(page.getByText("-0.2540 cosine")).toBeVisible();
  await expect(page.locator(".vs-reader img")).toHaveCount(0);
  await expect(page.locator(".vs-reader h2")).toHaveText(title);
  expect(await page.locator("mark").textContent()).toBe(excerpt);
  expect(await page.locator(".vs-original").textContent()).toBe(text);
  expect(page.url()).toMatch(/\/workspace$/);
});

test("blocked clipboard opens a selectable full citation and restores focus", async ({ page }) => {
  await page.addInitScript(() =>
    Object.defineProperty(navigator, "clipboard", {
      value: {
        writeText: async () => {
          throw new Error("blocked");
        },
      },
    }),
  );
  await ready(page);
  await submit(page);
  await button(page, "Copy citation").click();
  await expect(page.getByLabel("Full citation")).toHaveValue(
    excerpt.replaceAll("\r\n", "\n") +
      "\n\n— " +
      title +
      " (" +
      filename +
      ") · Page 1 · Version 3 · [" +
      start +
      ", " +
      end +
      ")",
  );
  await page.keyboard.press("Escape");
  await expect(button(page, "Copy citation")).toBeFocused();
});

test("late source reply cannot overwrite a different copy or start obsolete queued reads", async ({
  page,
}) => {
  const slow = gate(),
    entered = gate();
  let busy = false,
    reads = 0;
  const second = {
    ...hit,
    rank: 2,
    evidence: {
      ...evidence,
      document_id: "b",
      occurrence_id: "o2",
      excerpt: "second",
      source_start: 0,
      source_end: 6,
    },
  };
  await page.route("**/search", (r) =>
    answer(r, { ...results, returned: { semantic: 2 }, rankings: { semantic: [hit, second] } }),
  );
  await page.route("**/documents/a/pages/1?version=3", async (r) => {
    busy = true;
    entered.release();
    await slow.wait;
    busy = false;
    await answer(r, source);
  });
  await page.route("**/documents/b", (r) => {
    expect(busy).toBe(false);
    reads++;
    return answer(r, { ...detail, id: "b" });
  });
  await page.route("**/documents/b/pages/1?version=3", (r) =>
    answer(r, { ...source, document_id: "b", text: "second" }),
  );
  await ready(page);
  await submit(page);
  await entered.wait;
  const rows = page.locator(".vs-row");
  for (const i of [1, 0, 1]) await rows.nth(i).click();
  await expect(page.locator("mark")).toHaveCount(0);
  slow.release();
  await expect(page.locator("mark")).toHaveText("second");
  expect(reads).toBe(1);
});

test("stale, missing, mismatched and incorrect page slices disable copy until a fresh search", async ({
  page,
}) => {
  await ready(page);
  for (const [code, body] of [
    [409, { code: "STALE_CITATION" }],
    [404, { code: "NOT_FOUND" }],
    [200, { ...source, page_id: "wrong" }],
    [200, { ...source, text: "x" }],
    [200, { ...source, text: text.replaceAll("first", "other") }],
  ] as const) {
    await page.route("**/documents/a/pages/**", (r) => answer(r, body, code));
    await Promise.all([page.waitForResponse("**/documents/a/pages/**"), submit(page)]);
    await expect(button(page, "Refresh and search again")).toBeVisible();
    await expect(page.locator("mark")).toHaveCount(0);
    await expect(button(page, "Copy citation")).toHaveCount(0);
    await expect(page.locator(".vs-row")).toBeEnabled();
  }
  await page.route("**/documents/a/pages/**", (r) => answer(r, source));
  await button(page, "Refresh and search again").click();
  await expect(page.locator("mark")).toBeVisible();
  await page.route("**/documents/a", (r) => answer(r, { ...detail, collection_revision: 8 }));
  await submit(page);
  await expect(button(page, "Refresh and search again")).toBeVisible();
  await expect(button(page, "Copy citation")).toHaveCount(0);
});

test("rejects infinite scores, malformed rankings and mismatched units", async ({ page }) => {
  await ready(page);
  for (const body of [
    JSON.stringify(results).replace("-0.254", "1e999"),
    JSON.stringify(results).replace('"cosine"', '"bm25"'),
    JSON.stringify({ ...results, returned: { semantic: 0 } }),
  ]) {
    await page.route("**/search", (r) => r.fulfill({ body }));
    await Promise.all([page.waitForResponse("**/search"), submit(page)]);
    await expect(page.locator(".vs").getByRole("alert")).toContainText("unexpected response");
    await expect(page.locator(".vs-row")).toHaveCount(0);
  }
});

test("bounded busy retries, manual retry and explicit keyword fallback", async ({ page }) => {
  let calls = 0;
  await page.route("**/search", (r) => {
    calls++;
    return answer(r, { code: "WORKSPACE_BUSY" }, 503);
  });
  await ready(page);
  await submit(page);
  await expect(page.locator(".vs").getByRole("alert")).toContainText("still running");
  expect(calls).toBe(3);
  await page.route("**/search", (r) =>
    answer(r, { code: "MODEL_UNAVAILABLE", message: "<svg>private data" }, 503),
  );
  await button(page, "Retry search").click();
  await button(page, "Switch to Keyword").click();
  await expect(page.locator("#question")).toHaveValue(query);
  await expect(page.getByText(/private data/)).toHaveCount(0);
  await page.route("**/search", (r) => {
    expect(r.request().postDataJSON()).toEqual({ ...request, mode: "lexical" });
    return answer(r, lexical);
  });
  await submit(page);
  await expect(page.getByText("No keyword matches")).toBeVisible();
});

test("history saving is opt-in once even on busy and lost replies", async ({ page }) => {
  const posted: boolean[] = [];
  await ready(page);
  await page.route("**/search", (r) => {
    posted.push(r.request().postDataJSON().save_history);
    return posted.length === 1
      ? answer(r, { code: "WORKSPACE_BUSY" }, 503)
      : posted.length === 2
        ? r.abort()
        : answer(r, results);
  });
  const save = page.getByLabel("Save this search");
  await save.check();
  await submit(page);
  await expect(page.locator(".vs").getByRole("alert")).toContainText("still running");
  await expect(save).not.toBeChecked();
  await save.check();
  await submit(page);
  await expect(page.getByText(/Check History before/)).toBeVisible();
  await button(page, "Retry search").click();
  await expect(page.locator("mark")).toBeVisible();
  expect(posted).toEqual([true, true, false]);
});

test("an ambiguous document write preserves the draft and reconciles before any new save", async ({
  page,
}) => {
  let writes = 0,
    reads = 0;
  await page.route("**/api/v1/documents", (r) => {
    writes++;
    return r.abort();
  });
  await page.route("**/api/v1/documents?*", (r) => {
    reads++;
    return answer(r, { collection_revision: 7, total: 1, items: [detail] });
  });
  await ready(page);
  await button(page, "Documents").click();
  await button(page, "Add document").click();
  await page.getByPlaceholder("Document title").fill("Draft");
  await page.getByLabel(/Note text/).fill(query);
  const before = reads;
  await button(page, "Save").click();
  await expect(page.getByText(/Save could not be confirmed/)).toBeVisible();
  await expect(page.getByLabel(/Note text/)).toHaveValue(query);
  await expect(button(page, "Save")).toBeDisabled();
  await button(page, "Check documents").click();
  await expect.poll(() => reads).toBeGreaterThan(before);
  expect(writes).toBe(1);
});

test("file limit is local and quota rejection keeps the file for review", async ({ page }) => {
  let writes = 0;
  await page.route("**/documents/file", (r) => {
    writes++;
    return answer(r, { code: "QUOTA_EXCEEDED" }, 409);
  });
  await ready(page);
  await button(page, "Documents").click();
  await button(page, "Add document").click();
  await button(page, "Choose file").click();
  const browse = page.locator("input[type=file]");
  await browse.setInputFiles({
    name: "test.pdf",
    mimeType: "application/pdf",
    buffer: Buffer.alloc(5242881),
  });
  await button(page, "Save").click();
  await expect(page.getByText("Choose a file up to 5 MiB.")).toBeVisible();
  expect(writes).toBe(0);
  await browse.setInputFiles({
    name: "note.txt",
    mimeType: "text/plain",
    buffer: Buffer.from(query),
  });
  await button(page, "Save").click();
  await expect(page.locator(".vs").getByRole("alert")).toContainText("collection is full");
  await expect(page.getByText(/note.txt/)).toBeVisible();
  expect(writes).toBe(1);
});

test("comparison keeps the selected occurrence and never invents a missing rank", async ({
  page,
}) => {
  let count = 0;
  await page.route("**/search", (r) => {
    count++;
    expect(r.request().postDataJSON()).toEqual({ ...request, mode: "compare", alpha: 0.5 });
    return answer(r, {
      ...results,
      mode: "compare",
      alpha: 0.5,
      returned: { semantic: 1, lexical: 1, hybrid: 1 },
      rankings: {
        semantic: [hit],
        lexical: [
          {
            ...hit,
            score: 2,
            score_type: "bm25",
            evidence: { ...evidence, occurrence_id: "other" },
          },
        ],
        hybrid: [{ ...hit, score_type: "hybrid" }],
      },
    });
  });
  await ready(page);
  await button(page, "Search settings").click();
  await page.getByLabel(/Approximate search/).check();
  await page.getByLabel(/Search breadth/).fill("8193");
  await expect(button(page, "Done")).toBeDisabled();
  await page.getByLabel(/Search breadth/).fill("45");
  await button(page, "Done").click();
  await button(page, "Compare").click();
  await submit(page);
  await page.getByText("Outside shown results").click();
  await expect(page.getByText(/selected passage is outside/)).toBeVisible();
  await expect(page.locator("mark")).toHaveCount(0);
  await page.locator(".vs-comparison button").last().click();
  await expect(page.locator("mark")).toHaveText(excerpt);
  await button(page, "Search settings").click();
  await button(page, "Reset to defaults").click();
  await button(page, "Done").click();
  await expect(button(page, "Meaning")).toHaveAttribute("aria-pressed", "true");
  expect(count).toBe(1);
});

test("history displays newest first, pages to a partial page and confirms clearing", async ({
  page,
}) => {
  let total = 11,
    deletes = 0;
  await page.route("**/history?*", (r) => {
    const offset = Number(new URL(r.request().url()).searchParams.get("offset"));
    const entries = Array.from({ length: total }, (_, i) => ({
      id: 11 - i,
      created_at: new Date(1710000000000 - i * 1000).toISOString(),
      collection_revision: 7,
      request: { ...request, query: "Drill " + (11 - i) },
    }));
    return answer(r, { items: entries.slice(offset, offset + 10), total });
  });
  await page.route("**/history", (r) => {
    expect(r.request().method()).toBe("DELETE");
    deletes++;
    total = 0;
    return answer(r, { removed: 11 });
  });
  await ready(page);
  await button(page, "History").click();
  await expect(page.locator(".vs-item strong").first()).toHaveText("Drill 11");
  await button(page, "Next").click();
  await expect(page.locator(".vs-item strong")).toHaveText("Drill 1");
  await button(page, "Clear history").click();
  await page.keyboard.press("Escape");
  expect(deletes).toBe(0);
  await button(page, "Clear history").click();
  await button(page, "Confirm clear").click();
  await expect(page.getByText("No saved searches")).toBeVisible();
  expect(deletes).toBe(1);
});

test("reconciliation after a lost first write keeps the editor open even as status becomes nonempty", async ({
  page,
}) => {
  let committed = false;
  await page.route("**/workspace/status", (r) =>
    answer(
      r,
      committed
        ? { ...status, documents: 1 }
        : { ...status, collection_revision: 6, documents: 0, characters: 0, occurrences: 0 },
    ),
  );
  await page.route("**/api/v1/documents", (r) => {
    committed = true;
    return r.abort();
  });
  await page.goto("/workspace");
  await button(page, "Paste text").click();
  await page.getByPlaceholder("Document title").fill("First draft");
  await page.getByLabel(/Note text/).fill(query);
  await button(page, "Save").click();
  await expect(page.locator(".vs-usage")).toContainText("1 / 32");
  await expect(page.getByLabel(/Note text/)).toHaveValue(query);
  await expect(button(page, "Save")).toBeDisabled();
  await button(page, "Check documents").click();
  await expect(page.locator(".vs-item")).toHaveCount(1);
});

test("committed save with a failed detail refresh offers a search retry without saving again", async ({
  page,
}) => {
  let writes = 0,
    searches = 0;
  await page.route("**/api/v1/documents", (r) => {
    writes++;
    return answer(r, { id: "added", version: 1, collection_revision: 8, deleted: false }, 201);
  });
  await page.route("**/workspace/status", (r) =>
    answer(r, { ...status, collection_revision: writes ? 8 : 7 }),
  );
  await page.route("**/documents/added", (r) => r.abort());
  await page.route("**/search", (r) =>
    ++searches === 1
      ? answer(r, { code: "INDEX_UNAVAILABLE" }, 503)
      : answer(r, { ...results, collection_revision: 8 }),
  );
  await page.route("**/documents/a", (r) => answer(r, { ...detail, collection_revision: 8 }));
  await ready(page);
  await button(page, "Documents").click();
  await button(page, "Add document").click();
  await page.getByPlaceholder("Document title").fill("Saved");
  await page.getByLabel(/Note text/).fill(query);
  await button(page, "Save").click();
  await expect(page.getByText(/details could not be refreshed/)).toBeVisible();
  await button(page, "Search").click();
  await submit(page);
  await expect(page.getByText(/Indexing failed/)).toBeVisible();
  await button(page, "Retry search").click();
  await expect(page.locator("mark")).toBeVisible();
  expect(writes).toBe(1);
});
