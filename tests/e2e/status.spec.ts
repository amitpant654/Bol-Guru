import { expect, test } from "@playwright/test";

test("status page renders real health from the API", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "BoloGuru" })).toBeVisible();
  await expect(page.getByText(/Phase 2/)).toBeVisible();
  const status = page.getByRole("list", { name: "Service status" });
  await expect(status.getByText("Database")).toBeVisible();
  await expect(status.locator("li", { hasText: "Database" })).toContainText("OK");
  await expect(status.locator("li", { hasText: "Redis" })).toContainText("OK");
  await expect(status.locator("li", { hasText: "Worker" })).toContainText("OK");
});

test("voice is reported unavailable when OPENAI_API_KEY is not set", async ({ page, request }) => {
  const health = await (await request.get("/api/health")).json();
  test.skip(health.voice.configured, "stack has OPENAI_API_KEY set; this test covers the keyless state");
  await page.goto("/");
  await expect(
    page.getByText("Voice unavailable: OPENAI_API_KEY is not set on the server"),
  ).toBeVisible();
});

test("/api/* is proxied same-origin to the API", async ({ request }) => {
  const res = await request.get("/api/health");
  expect(res.status()).toBe(200);
  const body = await res.json();
  expect(body.phase).toBe(2);
  expect(JSON.stringify(body)).not.toContain("sk-");
});

test("PWA manifest is served", async ({ request }) => {
  const res = await request.get("/manifest.webmanifest");
  expect(res.ok()).toBe(true);
  expect((await res.json()).name).toBe("BoloGuru");
});
