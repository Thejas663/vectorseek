import { expect, test } from "@playwright/test";

const health = "**/api/v1/health";
const valid = { status: "healthy", service: "vectorseek-api", version: "1.2.3" };

test("shows the returned service version and checks again on request", async ({ page }) => {
  let calls = 0;
  await page.route(health, (route) =>
    route.fulfill({
      json: { ...valid, version: ++calls === 1 ? "1.2.3" : "1.2.4" },
    }),
  );
  await page.goto("/");
  const status = page.getByRole("status");
  await expect(status).toContainText("API connected");
  await expect(status).toContainText("v1.2.3");
  await page.getByRole("button", { name: "Check API connection" }).click();
  await expect(status).toContainText("v1.2.4");
  expect(calls).toBe(2);
});

test("keeps the example usable offline and recovers on retry", async ({ page }) => {
  await page.route(health, (route) => route.abort("connectionrefused"));
  await page.goto("/");
  await expect(page.getByRole("status")).toContainText("API unavailable");
  await page.getByRole("button", { name: "Meaning" }).click();
  await expect(page.getByText(/Passage B gives/)).toBeVisible();

  await page.route(health, (route) => route.fulfill({ json: valid }));
  await page.getByRole("button", { name: "Retry API connection" }).click();
  await expect(page.getByRole("status")).toContainText("API connected");
  await expect(page.getByRole("button", { name: "Meaning" })).toHaveAttribute(
    "aria-pressed",
    "true",
  );
});

test("times out a stalled request and allows another check", async ({ page }) => {
  await page.route(health, () => {});
  await page.goto("/");
  const status = page.getByRole("status");
  await expect(status).toContainText("Connecting");
  await expect(status).toContainText("Timed out", { timeout: 8000 });
  await expect(page.getByRole("button", { name: "Retry API connection" })).toBeEnabled();
});

test("rejects a successful response with a malformed version", async ({ page }) => {
  await page.route(health, (route) => route.fulfill({ json: { ...valid, version: 42 } }));
  await page.goto("/");
  await expect(page.getByRole("status")).toContainText("Invalid response");
});

test("distinguishes malformed JSON from network failure", async ({ page }) => {
  await page.route(health, (route) => route.fulfill({ body: "<html>bad gateway</html>" }));
  await page.goto("/");
  await expect(page.getByRole("status")).toContainText("Invalid response");
});

test("treats a non-success HTTP status as unavailable even with valid JSON", async ({ page }) => {
  await page.route(health, (route) => route.fulfill({ status: 503, json: valid }));
  await page.goto("/");
  await expect(page.getByRole("status")).toContainText("API unavailable");
  await expect(page.getByRole("status")).toContainText("HTTP 503");
});

test("keyboard changes the highlights and explains the intent", async ({ page }) => {
  await page.route(health, (route) => route.fulfill({ json: valid }));
  await page.goto("/");
  const keyword = page.getByRole("button", { name: "Keyword" });
  const meaning = page.getByRole("button", { name: "Meaning" });
  const passages = page.getByRole("article");

  await expect(keyword).toHaveAttribute("aria-pressed", "true");
  await expect(passages.first().locator("mark")).toHaveText(["score", "last two overs"]);
  await keyword.focus();
  await page.keyboard.press("Tab");
  await expect(meaning).toBeFocused();
  await page.keyboard.press("Space");
  await expect(meaning).toHaveAttribute("aria-pressed", "true");
  await expect(passages.first().locator("mark")).toHaveCount(0);
  await expect(passages.last().locator("mark")).toHaveText([
    "death overs",
    "target the shorter boundary",
    "turn singles into twos",
  ]);
  await expect(page.getByText(/a cricket term for the final overs/)).toBeVisible();
  await keyword.click();
  await expect(page.getByText(/describes the scoreboard/)).toBeVisible();
});

test("fits both perspectives at phone, tablet and desktop widths", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (error) => errors.push(error.message));
  page.on("console", (message) => {
    if (message.type() === "error") errors.push(message.text());
  });
  await page.route(health, (route) => route.fulfill({ json: valid }));
  await page.goto("/");
  await expect(page.getByRole("status")).toContainText("API connected");
  await page.evaluate(() => document.fonts.ready);
  for (const [width, height] of [
    [320, 568],
    [390, 844],
    [768, 1024],
    [1280, 800],
    [1440, 900],
  ]) {
    await page.setViewportSize({ width, height });
    for (const name of ["Keyword", "Meaning"]) {
      await page.getByRole("button", { name }).click();
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width);
      await expect(page.getByRole("link", { name: "API docs" })).toBeVisible();
    }
  }
  expect(errors).toEqual([]);
});
