/* global document,window,innerWidth,visualViewport */
import assert from "node:assert/strict";
import console from "node:console";
import { join } from "node:path";
import { mkdir } from "node:fs/promises";

export async function explore(page, api, q4, views, directory, status) {
  await mkdir(directory, { recursive: true });
  const button = (name) => page.getByRole("button", { name, exact: true });
  const click = (name) => button(name).click();
  const question = page.locator("#question");
  const limit = page.getByLabel("Results per method");
  const terms = page.locator(".vi-terms b");
  const active = page.locator(".vs-row[aria-pressed=true]");
  const mark = page.locator("mark:visible");
  const why = page.locator(".vi-explain:visible");
  const counter = { search: 0, projection: 0, occurrence: 0 };
  const track = (request) => {
    for (const type of Object.keys(counter))
      if (request.url().endsWith("/" + type)) counter[type]++;
  };
  page.on("request", track);
  const start = await status();
  let largest = 0;
  async function shot(name, w) {
    await page.evaluate(() => document.fonts.ready);
    await page.evaluate(
      () =>
        new Promise((resolve) =>
          window.requestAnimationFrame(() => window.requestAnimationFrame(() => resolve())),
        ),
    );
    const overflow = await page.evaluate(() =>
      Math.max(
        0,
        document.documentElement.scrollWidth - innerWidth,
        ...Array.from(
          document.querySelectorAll(".vi-map,.vi-explain,.vi-plot,.vs-page,dialog[open]"),
        ).map((el) => el.scrollWidth - el.clientWidth),
      ),
    );
    largest = Math.max(largest, overflow);
    await page.screenshot({ path: join(directory, w + "-" + name + ".png") });
    assert.equal(overflow, 0, name + " " + w);
  }
  const submit = async () => {
    const next = page.waitForResponse(
      (r) => r.url() === api + "search" && r.request().method() === "POST",
    );
    await question.press("Enter");
    const reply = await next;
    assert.equal(reply.status(), 200);
    const data = await reply.json();
    assert.equal(reply.request().postDataJSON().explain, true);
    await page.locator(".vs-row").first().waitFor();
    return data;
  };
  const apply = async (alpha) => {
    const n = counter.search;
    await page.getByRole("slider").fill(String(alpha));
    await page.getByText(/Applied weight/).waitFor();
    assert.equal(counter.search, n);
    const data = await submit();
    assert.equal(data.alpha, alpha);
    return data;
  };
  await click("Compare");
  await limit.selectOption("10");
  await question.fill(q4);
  const result = await submit();
  await mark.waitFor();
  const hit = result.rankings.semantic[0],
    e = hit.evidence;
  assert.deepEqual(
    [e.filename, e.page_number, e.source_start, e.source_end],
    ["03-facing-yorkers.txt", 1, 0, 423],
  );
  const explanation = hit.explanation;
  await click("Why this result?");
  await why.waitFor();
  assert.deepEqual(await terms.allTextContents(), ["bat", "with", "a"]);
  for (const key of ["lexical_weighted", "semantic_weighted", "sum", "cosine"])
    assert.ok((await why.innerText()).includes(explanation[key].toFixed(6)), key);
  await page.locator(".vi-math>summary").click();
  for (const t of explanation.matches)
    assert.ok((await why.innerText()).includes(t.contribution.toFixed(10)));
  await page.locator(".vi-term>summary").first().click();
  await page.locator(".vi-math").evaluate((el) => el.scrollIntoView({ block: "start" }));
  await shot("formula", 1440);
  await page.locator(".vi-math>summary").click();
  await why.evaluate((el) => (el.scrollTop = 0));
  await page.evaluate(() => window.scrollTo(0, 0));
  await shot("why", 1440);
  await page.locator(".vs-comparison button").last().click();
  for (const a of [0.4, 0.45]) {
    const data = await apply(a);
    const [leader, second] = data.rankings.hybrid;
    const run = a === 0.4 ? leader : second;
    assert.equal(run.evidence.source_start, 383);
    assert.equal(run.evidence.filename, "11-running-between-wickets.txt");
    assert.equal((a === 0.4 ? second : leader).evidence.occurrence_id, e.occurrence_id);
    await why.waitFor();
    assert.ok((await active.innerText()).includes("Facing yorkers"));
    for (const h of [leader, second])
      assert.ok((await why.innerText()).includes(h.score.toFixed(6)));
    await page.evaluate(() => window.scrollTo(0, 0));
    await shot("weight" + a * 100, 1440);
  }
  await click("Source");
  await mark.waitFor();
  assert.equal(await mark.textContent(), e.excerpt);
  await click("Why this result?");
  const req = page.waitForResponse(api + "workspace/projection");
  await click("Passage map");
  const wire = await req,
    projection = await wire.json();
  assert.equal(wire.status(), 200);
  assert.equal(projection.displayed, 15);
  assert.ok(Math.abs(projection.retained - 0.30635456) < 1e-5);
  const plot = page.locator(".vi-plot");
  await plot.waitFor();
  await mark.waitFor();
  assert.equal(await page.locator(".vi-point").count(), 15);
  assert.equal(await mark.textContent(), e.excerpt);
  await shot("map", 1440);
  await page.keyboard.press("Escape");
  await why.waitFor();
  await page.waitForFunction(() => document.activeElement?.classList.contains("vi-map-button"));
  const before = counter.search;
  for (const [width, height] of views) {
    await page.setViewportSize({ width, height });
    const phone = width < 920;
    if (phone) await active.click();
    await why.waitFor();
    await page.evaluate(() => window.scrollTo(0, 0));
    await shot("reversal", width);
    if (phone) await click("Back to results");
    await click("Passage map");
    await plot.waitFor();
    await page.locator(".vi-map").evaluate((el) => el.scrollIntoView());
    if (!phone) await mark.waitFor();
    await shot("map", width);
    const scale = await plot.evaluate((el) => {
      const svg = el.querySelector("svg");
      return (
        Math.abs(svg.clientWidth - svg.viewBox.baseVal.width) +
        Math.abs(svg.clientHeight - svg.viewBox.baseVal.height)
      );
    });
    assert.ok(scale <= 1);
    await page.locator(".vi-neighbor").nth(1).click();
    await mark.waitFor();
    assert.equal(await mark.textContent(), result.rankings.semantic[1].evidence.excerpt);
    await shot("linked", width);
    if (phone) await click("Back to map");
    await click("Back to results");
    await active.waitFor();
  }
  assert.equal(counter.projection, 1);
  assert.equal(counter.search, before);
  await page.setViewportSize({ width: 640, height: 400 });
  await click("Passage map");
  const session = await page.context().newCDPSession(page);
  await session.send("Emulation.setPageScaleFactor", { pageScaleFactor: 2 });
  await page.waitForFunction(() => visualViewport.scale === 2);
  await shot("zoom", 640);
  await session.send("Emulation.setPageScaleFactor", { pageScaleFactor: 1 });
  await session.detach();
  await click("Back to results");
  await page.setViewportSize({ width: 1440, height: 900 });
  for (const [a, unit] of [
    [0, "bm25"],
    [1, "cosine"],
    [0.5, "hybrid"],
  ]) {
    const data = await apply(a);
    const top = data.rankings.hybrid[0];
    assert.equal(top.score_type, unit);
    await page.locator(".vs-row").first().click();
    if (!(await why.isVisible())) await click("Why this result?");
    await why.waitFor();
    assert.ok((await why.innerText()).includes(top.score.toFixed(6)));
    assert.equal(await page.locator(".vi-bar").count(), a === 0.5 ? 1 : 0);
    if (a !== 0.5) assert.notEqual(top.score, top.explanation.sum);
  }
  await click("Meaning");
  await limit.selectOption("3");
  await submit();
  await mark.waitFor();
  await click("Passage map");
  await plot.waitFor();
  const lookup = page.waitForResponse(api + "workspace/occurrence");
  await page.locator(".vi-neighbor").nth(12).click();
  const target = await (await lookup).json();
  await page.waitForFunction(
    (t) => document.querySelector(".vi-map mark")?.textContent === t,
    target.excerpt,
  );
  assert.equal(target.occurrence_id, projection.points[12].occurrence_id);
  await click("Back to results");
  await active.waitFor();
  assert.equal(counter.projection, 2);
  await page.setViewportSize({ width: 390, height: 844 });
  await click("Compare");
  await limit.selectOption("10");
  await question.fill(q4);
  await submit();
  await active.click();
  await click("Why this result?");
  await why.waitFor();
  await shot("explanation", 390);
  await click("Back to results");
  await page.locator(".vs-comparison button").last().click();
  for (const a of [0.4, 0.45]) {
    const data = await apply(a);
    await active.click();
    await why.waitFor();
    assert.ok((await why.innerText()).includes(data.rankings.hybrid[0].score.toFixed(6)));
    await click("Back to results");
  }
  await click("Meaning");
  await limit.selectOption("3");
  await submit();
  await click("Passage map");
  await plot.waitFor();
  const unlisted = page.waitForResponse(api + "workspace/occurrence");
  await page.locator(".vi-neighbor").nth(12).click();
  assert.equal((await (await unlisted).json()).occurrence_id, target.occurrence_id);
  await mark.waitFor();
  assert.equal(await mark.textContent(), target.excerpt);
  await shot("outside", 390);
  await click("Back to map");
  await click("Back to results");
  await page.setViewportSize({ width: 1440, height: 900 });
  const finish = await status();
  assert.equal(finish.history, start.history);
  assert.equal(finish.runtime.projection_builds, 1);
  assert.deepEqual(counter, { search: 11, projection: 3, occurrence: 2 });
  assert.equal(
    finish.runtime.query_calls - start.runtime.query_calls,
    counter.search + counter.projection,
  );
  assert.equal(finish.runtime.vector_builds, 1);
  assert.equal(finish.runtime.exact_builds, 1);
  page.off("request", track);
  console.log(
    "Real insights",
    counter,
    "variance",
    projection.variance,
    "map bytes",
    (await wire.body()).length,
    "overflow",
    largest,
  );
}
