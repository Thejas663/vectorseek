// Real production + loopback API. No interception or fixture answers in the application.
/* global document, innerWidth, window, performance, requestAnimationFrame, scrollY, navigator, visualViewport, localStorage, sessionStorage, location */
import { Buffer } from "node:buffer";
import console from "node:console";
import { URL } from "node:url";
import { chromium } from "playwright";
import assert from "node:assert/strict";
import process from "node:process";
import { mkdir } from "node:fs/promises";
import { join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { explore } from "./insights.mjs";

const [web, origin, scenario, directory, pdf] = process.argv.slice(2);
const api = origin + "/api/v1/";
const browser = await chromium.launch({
  channel: process.env.PLAYWRIGHT_CHANNEL ?? (process.platform === "darwin" ? "chrome" : undefined),
});
const context = await browser.newContext({
  viewport: { width: 1440, height: 900 },
  permissions: ["clipboard-write", "clipboard-read"],
  reducedMotion: "reduce",
});
const page = await context.newPage();
page.setDefaultTimeout(18000);
const views = [
  [1440, 900],
  [1280, 800],
  [768, 1024],
  [390, 844],
  [320, 568],
];
const q4 = "What should I do with my bat when a delivery lands right by my toes?";
const q11 = "What should a wicketkeeper move first when collecting a delivery?";
const question = page.locator("#question");
const rows = page.locator(".vs-row");
const mark = page.locator(".vs-original mark");
const button = (name, p = page) => p.getByRole("button", { name, exact: true });
const click = async (name) => button(name).click();
const counts = async () => {
  // Probes run outside the page's queue and can overlap an in-flight page read.
  for (let attempt = 0; ; attempt++) {
    const r = await context.request.get(api + "workspace/status");
    if (r.status() !== 503 || attempt === 2) {
      assert.equal(r.status(), 200);
      return r.json();
    }
    assert.equal((await r.json()).code, "WORKSPACE_BUSY");
    const seconds = Number(r.headers()["retry-after"]);
    assert.ok(seconds > 0 && seconds <= 5);
    console.log("Busy during read-only status probe, retrying after", seconds, "s");
    await delay(1000 * seconds);
  }
};
const errors = [],
  traffic = [],
  consoleText = [],
  posted = [];
let widest = 0;
context.on("request", (r) => {
  traffic.push(r.url());
  if (r.url() === api + "search") posted.push(r.postDataJSON());
});
context.on("page", watch);
function watch(p) {
  p.on("pageerror", (e) => errors.push(e.message));
  p.on("console", (m) => consoleText.push(m.text()));
}
watch(page);
async function shot(name, width) {
  await page.evaluate(() => document.fonts.ready);
  const overflow = await page.evaluate(() =>
    Math.max(
      0,
      document.documentElement.scrollWidth - innerWidth,
      ...Array.from(document.querySelectorAll("dialog[open],.vs-page")).map(
        (el) => el.scrollWidth - el.clientWidth,
      ),
    ),
  );
  widest = Math.max(widest, overflow);
  await page.screenshot({
    path: join(directory, width + "-" + name + ".png"),
    animations: "disabled",
  });
  if (overflow) console.error({ name, width, overflow });
}
async function all(name) {
  for (const [width, height] of views) {
    await page.setViewportSize({ width, height });
    await page.evaluate(() => window.scrollTo(0, 0));
    await shot(name, width);
  }
  await page.setViewportSize({ width: 1440, height: 900 });
}
async function search(text, mode = "Meaning") {
  await click(mode);
  await question.fill(text);
  const response = page.waitForResponse(
    (r) => r.url() === api + "search" && r.request().method() === "POST",
  );
  await question.press("Enter");
  const r = await response;
  assert.equal(r.status(), 200);
  assert.equal(r.headers()["cache-control"], "no-store");
  assert.equal(r.headers()["access-control-allow-origin"], web);
  const result = await r.json();
  if (Object.values(result.returned).some(Boolean)) await rows.first().waitFor();
  else await page.locator(".vs-zero").waitFor();
  return result;
}
async function settled() {
  await page.waitForFunction(() => !!document.querySelector(".vs-original mark"));
  await page.evaluate(() => document.fonts.ready);
}
async function timed() {
  const response = page.waitForResponse((r) => r.url() === api + "search");
  await page.evaluate(() => {
    const form = document.querySelector("form");
    window.timings = {};
    form.addEventListener(
      "submit",
      () => {
        const start = performance.now();
        const oldRow = document.querySelector(".vs-row"),
          oldMark = document.querySelector(".vs-original mark");
        function painted() {
          const row = document.querySelector(".vs-row"),
            current = document.querySelector(".vs-original mark");
          if (!window.timings.list && row !== oldRow && row?.getBoundingClientRect().height)
            window.timings.list = performance.now() - start;
          if (current !== oldMark && current?.getBoundingClientRect().height)
            window.timings.source = performance.now() - start;
          else requestAnimationFrame(painted);
        }
        requestAnimationFrame(painted);
      },
      { once: true, capture: true },
    );
  });
  await question.press("Enter");
  const r = await response;
  assert.equal(r.status(), 200);
  const result = await r.json();
  await page.waitForFunction(() => window.timings.source);
  return {
    ...(await page.evaluate(() => window.timings)),
    api: result.timing_ms,
    first: result.rankings.semantic[0],
  };
}
const median = (values) => {
  const sorted = values.toSorted((a, b) => a - b);
  const n = sorted.length;
  return (sorted[Math.floor(n / 2)] + sorted[Math.floor((n - 1) / 2)]) / 2;
};
async function demo() {
  await question.waitFor();
  assert.equal(await page.locator(".vs-info").innerText(), "Temporary demo");
  const initial = await counts();
  assert.deepEqual(
    [
      initial.documents,
      initial.occurrences,
      initial.history,
      initial.runtime.encoder_initializations,
    ],
    [12, 15, 0, 0],
  );
  await all("initial");
  await page.reload();
  await question.waitFor();
  const second = await context.newPage();
  await second.goto(web + "/workspace");
  await second.locator("#question").waitFor();
  await second.close();
  assert.deepEqual(await counts(), initial);
  await click(q4);
  assert.equal(await question.inputValue(), q4);
  const cold = await timed();
  assert.deepEqual(posted, [
    { query: q4, mode: "semantic", index: "exact", explain: true, save_history: false, top_k: 3 },
  ]);
  assert.equal(cold.first.evidence.filename, "03-facing-yorkers.txt");
  assert.ok(Math.abs(cold.first.score - 0.652583) < 0.00001);
  const e = cold.first.evidence;
  assert.deepEqual([e.page_number, e.source_start, e.source_end], [1, 0, 423]);
  assert.ok(
    e.excerpt.includes("Keep the bat lift compact and bring the blade down beside the front pad."),
  );
  assert.equal(await mark.textContent(), e.excerpt);
  const reference = await context.request.get(
    api + "documents/" + encodeURIComponent(e.document_id) + "/pages/1?version=" + e.version,
  );
  assert.equal(
    Array.from((await reference.json()).text)
      .slice(e.source_start, e.source_end)
      .join(""),
    e.excerpt,
  );
  await click("Copy citation");
  await button("Copied").waitFor();
  const copied = await page.evaluate(() => navigator.clipboard.readText());
  for (const part of [e.excerpt, e.filename, "Page 1", "Version 1", "[0, 423)"])
    assert.ok(copied.includes(part));
  const before = await counts();
  const warm = [];
  for (let i = 0; i < 12; i++) warm.push(await timed());
  const after = await counts();
  assert.deepEqual(after.runtime, {
    ...before.runtime,
    query_calls: before.runtime.query_calls + 12,
  });
  console.log(
    JSON.stringify({
      cold: { ...cold, first: cold.first.score },
      samples: warm.length,
      medianList: median(warm.map((t) => t.list)),
      medianSource: median(warm.map((t) => t.source)),
      embedding: median(warm.map((t) => t.api.embedding)),
      lookup: median(warm.map((t) => t.api.lookup)),
      before: before.runtime,
      after: after.runtime,
    }),
  );
  for (const [width, height] of views) {
    await page.setViewportSize({ width, height });
    await page.evaluate(() => window.scrollTo(0, 0));
    if (width >= 920) await settled();
    else await page.locator(".vs-reader").waitFor({ state: "hidden" });
    await shot("results", width);
    if (width < 920) {
      await rows.first().focus();
      const scroll = await page.evaluate(() => scrollY);
      await rows.first().press("Enter");
      await settled();
      await shot("source", width);
      await click("Back to results");
      await page.waitForFunction(() => document.activeElement?.classList.contains("vs-row"));
      assert.equal(await page.evaluate(() => scrollY), scroll);
    }
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.getByLabel("Results per method").selectOption("15");
  for (const [q, target, ranks] of [
    [q4, "03-facing-yorkers.txt", [7, 1, 1]],
    [q11, "09-wicketkeeping.txt", [5, 12, 9]],
  ]) {
    const n = posted.length;
    const response = await search(q, "Compare");
    await settled();
    assert.equal(response.alpha, 0.5);
    const found = ["lexical", "semantic", "hybrid"].map((k) =>
      response.rankings[k].find((h) => h.evidence.filename === target),
    );
    assert.deepEqual(
      found.map((h) => h.rank),
      ranks,
    );
    assert.equal(new Set(found.map((h) => h.evidence.occurrence_id)).size, 1);
    console.log(
      target,
      found.map((h) => [h.rank, h.score]),
    );
    await rows.nth(ranks[1] - 1).click();
    await page
      .locator(".vs-comparison")
      .getByText("#" + ranks[0], { exact: true })
      .first()
      .waitFor();
    for (const label of ["Keyword", "Hybrid", "Meaning"]) {
      await page
        .locator(".vs-comparison")
        .getByRole("button", { name: new RegExp(label) })
        .click();
      await settled();
      assert.equal(await mark.textContent(), found[0].evidence.excerpt);
    }
    assert.equal(posted.length, n + 1);
  }
  await page.getByLabel("Results per method").selectOption("10");
  await search(q4, "Compare");
  await settled();
  await all("compare");
  const last = await counts();
  assert.equal(last.runtime.query_calls, after.runtime.query_calls + 3);
  assert.equal(last.runtime.snapshot_builds, 1);
  assert.equal(last.history, 0);
  assert.equal(last.runtime.exact_builds, 1);
  assert.equal(last.runtime.vector_builds, 1);
  await explore(page, api, q4, views, join(directory, "..", "verified"), counts);
  await click("Documents");
  await button("Next").waitFor();
  await all("documents");
  await click("Next");
  await page.waitForFunction(() => document.querySelectorAll(".vs-item").length === 2);
  await click("Add document");
  await all("import");
  await page.keyboard.press("Escape");
  await click("History");
  await page.getByText("No saved searches").waitFor();
  await all("history-empty");
  await nav("Documents");
  await click("Add document");
  const drill = "Running between wickets " + "A".repeat(145);
  await page.getByPlaceholder("Document title").fill(drill);
  await noteBox.fill("Velvetcrease running drill. " + "backlift".repeat(25));
  await save();
  await page.reload();
  await question.waitFor();
  const other = await context.newPage();
  await other.goto(web + "/workspace");
  await other.getByText(/13 documents/).waitFor();
  await other.close();
  assert.equal((await counts()).documents, 13);
  await search(token, "Keyword");
  await settled();
  assert.equal(await page.locator(".vs-reader h2").textContent(), drill);
  await all("long");
  await page.setViewportSize({ width: 320, height: 568 });
  await rows.first().click();
  await settled();
  await shot("long-source", 320);
  await click("Show full title");
  assert.equal(await page.locator(".vs-reader h2").textContent(), drill);
  await click("Collapse title");
  await page.keyboard.press("Escape");
  await page.waitForFunction(() => document.activeElement?.classList.contains("vs-row"));
  await activate(button("Compare"));
  await tabTo(question);
  await page.keyboard.press("Enter");
  await activate(page.locator(".vs-comparison button").first());
  await activate(rows.first());
  await settled();
  await activate(button("Back to results"));
  await page.setViewportSize({ width: 640, height: 400 });
  const cdp = await context.newCDPSession(page);
  await cdp.send("Emulation.setPageScaleFactor", { pageScaleFactor: 2 });
  assert.equal(await page.evaluate(() => visualViewport.scale), 2);
  await shot("zoom", 640);
  await cdp.send("Emulation.setPageScaleFactor", { pageScaleFactor: 1 });
  await shot("reflow", 640);
  console.log(
    "Demo edit survived reload and new tab, keyboard comparison and 200% visual zoom verified",
  );
}

async function nav(name, p = page) {
  await button(name, p.getByRole("navigation")).click();
}
const note = "🏏 Velvetcrease training\n\nStart with a short backlift.";
const token = "velvetcrease";
const title = "Batting drill";
const items = page.locator(".vs-item");
const noteBox = page.getByLabel(/Note text/);
const dialog = page.getByRole("dialog");
const fileInput = page.locator("input[type=file]");
async function tabTo(locator) {
  await locator.waitFor();
  for (let moves = 0; moves < 80; moves++) {
    if (await locator.evaluate((el) => el === document.activeElement)) {
      assert.ok(await locator.evaluate((el) => el.matches(":focus-visible")));
      return;
    }
    await page.keyboard.press("Tab");
  }
  throw Error("Tab order did not reach " + locator);
}
async function activate(locator) {
  await tabTo(locator);
  await page.keyboard.press("Enter");
}
async function type(locator, value) {
  await tabTo(locator);
  await page.keyboard.insertText(value);
}
async function save() {
  await click("Save");
  await dialog.waitFor({ state: "hidden" });
  await page.getByText(/Document saved/).waitFor();
}
async function firstImport() {
  await page.getByText("Add your first document").waitFor();
  assert.equal((await counts()).documents, 0);
  await all("empty");
  await activate(button("Paste text"));
  await type(page.getByPlaceholder("Document title"), title);
  await type(noteBox, note);
  await activate(button("Preview"));
  await page.getByText(/Nothing saved/).waitFor();
  assert.equal((await counts()).documents, 0);
  await activate(button("Save"));
  await items.first().waitFor();
  await click("Add document");
  await click("Choose file");
  await fileInput.setInputFiles(pdf);
  await page.keyboard.press("Escape");
  await dialog.waitFor({ state: "hidden" });
  assert.equal((await counts()).documents, 1);
  await click("Add document");
  await click("Choose file");
  await fileInput.setInputFiles(pdf);
  await click("Preview");
  await page.getByText(/3 pages.*Nothing saved/).waitFor();
  await save();
  await page.getByText(/Page 2 has no extracted text/).waitFor();
  await items.nth(1).click();
  await dialog.getByText(/Scans may require OCR/).waitFor();
  await page.keyboard.press("Escape");
  await nav("Search");
  await page.getByLabel("Results per method").selectOption("10");
  const res = await search("call early", "Keyword");
  await settled();
  assert.deepEqual(res.rankings.lexical.map((h) => h.evidence.page_number).sort(), [1, 3]);
  const r = res.rankings.lexical.findIndex((h) => h.evidence.page_number === 1);
  await rows.nth(r).click();
  await page
    .locator(".vs-page-label")
    .getByText("Page 1")
    .or(page.locator(".vs-page-label", { hasText: "Page 1" }))
    .first()
    .waitFor();
  await click("Next page");
  await page.getByText(/No text on page 2/).waitFor();
  assert.equal(await mark.count(), 0);
  assert.equal(await button("Copy citation").count(), 0);
  await click("Next page");
  await page
    .locator(".vs-original")
    .getByText(/Turn for two/)
    .or(page.locator(".vs-original", { hasText: "Turn for two" }))
    .first()
    .waitFor();
  assert.equal(await mark.count(), 0);
  await click("Return to match");
  await settled();
  assert.ok((await mark.innerText()).includes("Call early and run the first one hard."));
  assert.equal((await counts()).history, 0);
  await page.getByLabel("Save this search").check();
  const before = await search(token);
  await settled();
  assert.equal(before.rankings.semantic[0].evidence.title, title);
  assert.equal(await page.getByLabel("Save this search").isChecked(), false);
  assert.equal((await counts()).history, 1);
  const { writeFile } = await import("node:fs/promises");
  await writeFile(
    join(pdf, "..", "evidence.json"),
    JSON.stringify({
      hit: before.rankings.semantic[0],
      pdf: res.rankings.lexical[0].evidence.document_id,
    }),
  );
  await nav("History");
  await items.first().waitFor();
  await all("history");
  await nav("Search");
  await question.fill("bat ".repeat(300));
  await question.press("Enter");
  await page.getByText(/256-token/).waitFor();
  assert.equal((await question.inputValue()).length, 1200);
  await all("failure");
  console.log("Preview, import, keyboard, PDF, history and token budget verified");
}
async function editNote(p) {
  await nav("Documents", p);
  await p.locator(".vs-item").filter({ hasText: title }).click();
  await button("Edit note", p).click();
  await p.getByLabel(/Note text/).waitFor();
}
async function readOriginal() {
  const { readFile } = await import("node:fs/promises");
  return JSON.parse(await readFile(join(pdf, "..", "evidence.json"), "utf8"));
}
async function changeSources() {
  await question.waitFor();
  const original = await readOriginal();
  const result = await search(token);
  await settled();
  assert.deepEqual(result.rankings.semantic[0], original.hit);
  assert.equal(await mark.textContent(), original.hit.evidence.excerpt);
  const tab = await context.newPage();
  await tab.goto(web + "/workspace");
  await editNote(tab);
  await tab.getByLabel(/Note text/).fill("Preserved second draft");
  await editNote(page);
  await noteBox.fill("Ambercrease drill. Keep the bat close.");
  await save();
  await button("Save", tab).click();
  await button("Review latest version", tab).waitFor();
  assert.equal(await tab.getByLabel(/Note text/).inputValue(), "Preserved second draft");
  await button("Review latest version", tab).click();
  await tab.getByText(/Latest version 2/).waitFor();
  await tab.close();
  await nav("Search");
  assert.equal((await search(token, "Keyword")).returned.lexical, 0);
  const updated = await search("ambercrease", "Keyword");
  await settled();
  assert.equal(updated.rankings.lexical[0].evidence.document_id, original.hit.evidence.document_id);
  await nav("History");
  await click("Rerun");
  await settled();
  assert.equal(posted.at(-1).save_history, false);
  await page.getByText(/Replayed on current sources/).waitFor();
  assert.equal((await counts()).history, 1);
  await nav("Documents");
  await items.filter({ hasText: "running.pdf" }).click();
  await click("Delete");
  await click("Confirm deletion");
  await page.getByText(/Document deleted/).waitFor();
  assert.equal((await counts()).documents, 1);
  console.log("Restart, exact citation recovery, stale tab, revision replay and deletion verified");
}
async function recover() {
  await question.waitFor();
  const original = await readOriginal();
  const result = await search("call early", "Compare");
  await settled();
  assert.equal(result.collection_revision, 4);
  for (const hit of Object.values(result.rankings).flat())
    assert.notEqual(hit.evidence.document_id, original.pdf);
  const reply = await context.request.get(api + "documents/" + original.pdf);
  assert.equal(reply.status(), 404);
  assert.equal((await counts()).history, 1);
  await nav("History");
  await activate(button("Remove saved search"));
  await page.getByText("No saved searches").waitFor();
  await nav("Search");
  await click("Meaning");
  await click("Search settings");
  await page.getByLabel(/Approximate search/).check();
  await page.getByLabel(/Search breadth/).fill("64");
  await click("Done");
  const ann = await search("ambercrease");
  await settled();
  assert.equal(ann.ef_search, 64);
  for (const value of [0, 0.5, 1]) {
    await click("Hybrid");
    await page.getByRole("slider").fill(String(value));
    const hybrid = await search("ambercrease", "Hybrid");
    await settled();
    assert.equal(hybrid.alpha, value);
    assert.equal(hybrid.index, "exact");
    assert.equal(
      hybrid.rankings.hybrid[0].score_type,
      value === 0 ? "bm25" : value === 1 ? "cosine" : "hybrid",
    );
  }
  const touch = await browser.newContext({
    viewport: { width: 320, height: 568 },
    hasTouch: true,
    isMobile: true,
    reducedMotion: "reduce",
  });
  const phone = await touch.newPage();
  await phone.goto(web + "/workspace");
  await phone.locator("#question").fill("ambercrease");
  await phone.locator("form button[type=submit],form .vs-main").first().tap();
  await phone.locator(".vs-row").first().tap();
  await phone.locator("mark").waitFor();
  await button("Back to results", phone).tap();
  assert.equal(await phone.locator("#question").inputValue(), "ambercrease");
  await touch.close();
  await nav("Documents");
  const upload = async (text) => {
    await fileInput.setInputFiles({
      name: "practice.txt",
      mimeType: "text/plain",
      buffer: Buffer.from(text),
    });
    await save();
  };
  for (const variant of ["left", "right"]) {
    await click("Add document");
    await click("Choose file");
    await upload("glovework " + variant);
  }
  await nav("Search");
  const duplicate = await search("glovework", "Keyword");
  await settled();
  assert.equal(duplicate.returned.lexical, 2);
  const ids = duplicate.rankings.lexical.map((h) => h.evidence.document_id);
  assert.notEqual(ids[0], ids[1]);
  await rows.nth(1).click();
  await page.waitForFunction(
    (t) => document.querySelector("mark")?.textContent === t,
    duplicate.rankings.lexical[1].evidence.excerpt,
  );
  await nav("Documents");
  await items.filter({ hasText: "practice.txt" }).first().click();
  await page.getByText("Document reference").click();
  const changed = await dialog.locator("code").textContent();
  await click("Replace file");
  await upload("Footwork");
  await nav("Search");
  const survivor = await search("glovework", "Keyword");
  await settled();
  assert.deepEqual(
    survivor.rankings.lexical.map((h) => h.evidence.document_id),
    ids.filter((id) => id !== changed),
  );
  console.log("Identical filename copies, versioned replacement and independent search verified");
  const orchard = "Prune dormant pear trees in winter. 🍐";
  const before = await counts();
  await nav("Documents");
  for (const suffix of ["A", "B"]) {
    await click("Add document");
    await page
      .getByPlaceholder("Document title")
      .fill("Orchard " + suffix + " " + suffix.repeat(140));
    await noteBox.fill(orchard);
    await save();
  }
  await nav("Search");
  const pair = await search("prune dormant pear trees", "Compare");
  await settled();
  const [one, two] = pair.rankings.semantic;
  assert.notEqual(one.evidence.occurrence_id, two.evidence.occurrence_id);
  assert.equal(one.evidence.excerpt, orchard);
  assert.equal(two.evidence.excerpt, orchard);
  await click("Why this result?");
  await page.locator(".vi-math").waitFor();
  await click("Passage map");
  const count = page.locator(".vi-point").filter({ hasText: "2 passages at this position" });
  await count.locator("circle").first().click({ force: true });
  const choices = dialog.locator(".vi-neighbor");
  await choices.first().waitFor();
  assert.equal(await dialog.locator(".vi-neighbor[tabindex='0']").count(), 1);
  await choices.first().focus();
  await page.keyboard.press("ArrowDown");
  assert.ok(await choices.nth(1).evaluate((el) => el === document.activeElement));
  await page.keyboard.press("Enter");
  await page.waitForFunction(
    (t) => document.querySelector(".vi-map h2.vs-short")?.textContent === t,
    two.evidence.title,
  );
  await page.locator(".vi-map mark").waitFor();
  assert.equal(await page.locator(".vi-map mark").textContent(), orchard);
  await click("Show full title");
  await shot("two-notes", 1440);
  assert.equal((await counts()).history, before.history);
  console.log("Personal map verified with identical notes, different IDs, long titles and Unicode");
  console.log(
    "Second restart, PDF absence, keyboard removal, HNSW, hybrid endpoints and phone touch verified",
  );
}

async function publication() {
  const writes = [];
  page.on("request", (r) => {
    if (r.method() === "POST" && r.url() === api + "documents") writes.push(r.url());
  });
  await click("Paste text");
  await page.getByPlaceholder("Document title").fill("Orchard notes");
  const text = "Winter orchard 🌳\nProtect young pear trees.";
  await noteBox.fill(text);
  await save();
  await nav("Search");
  await click("Compare");
  await question.fill("winter orchard");
  await page.getByLabel("Save this search").check();
  const failed = page.waitForResponse(api + "search");
  await question.press("Enter");
  const response = await failed;
  assert.equal(response.status(), 503);
  assert.equal((await response.json()).code, "INDEX_UNAVAILABLE");
  await page.getByText(/Indexing failed/).waitFor();
  assert.equal(await question.inputValue(), "winter orchard");
  assert.equal(await mark.count(), 0);
  const stale = await counts();
  assert.deepEqual(
    [stale.collection_revision, stale.indexed_revision, stale.history],
    [1, null, 0],
  );
  await click("Retry search");
  await settled();
  assert.equal(await mark.textContent(), text);
  assert.equal(await button("Copy citation").isEnabled(), true);
  assert.deepEqual(
    posted.map((r) => r.save_history),
    [true, false],
  );
  assert.equal(writes.length, 1);
  const valid = await counts();
  assert.deepEqual([valid.collection_revision, valid.indexed_revision, valid.history], [1, 1, 0]);
  console.log(
    "One saved note, actual failed exact build, preserved question, verified retry and no history",
  );
}

try {
  await mkdir(directory, { recursive: true });
  await page.goto(web + "/workspace");
  if (scenario === "demo") await demo();
  else if (scenario === "import") await firstImport();
  else if (scenario === "edit") await changeSources();
  else if (scenario === "recover") await recover();
  else if (scenario === "publication") await publication();
  else throw Error("Unknown scenario");
  assert.deepEqual(errors, []);
  assert.ok(traffic.every((url) => [origin, web].includes(new URL(url).origin)));
  assert.ok(traffic.every((url) => !decodeURIComponent(url).includes("velvetcrease")));
  assert.ok(!consoleText.join(" ").includes("velvetcrease"));
  assert.ok(
    await page.evaluate(
      () => !localStorage.length && !sessionStorage.length && !location.search && !location.hash,
    ),
  );
  console.log(
    "Browser verified",
    scenario,
    "maximum overflow",
    widest,
    "search requests",
    posted.length,
  );
  assert.equal(widest, 0);
} finally {
  await browser.close();
}
