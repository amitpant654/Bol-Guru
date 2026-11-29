import { expect, test } from "@playwright/test";

test("landing page shows the learning introduction without technical status", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Small steps. Big discoveries." })).toBeVisible();
  await expect(page.getByRole("link", { name: "Child sign in" })).toBeVisible();
  await expect(page.getByRole("list", { name: "Service status" })).toHaveCount(0);
  await expect(page.getByText("Technical service status")).toHaveCount(0);
  await expect(page.getByText("Database", { exact: true })).toHaveCount(0);
});

test("/api/* is proxied same-origin to the API", async ({ request }) => {
  const res = await request.get("/api/health");
  expect(res.status()).toBe(200);
  const body = await res.json();
  expect(body.phase).toBe(7);
  expect(JSON.stringify(body)).not.toContain("sk-");
});

test("PWA manifest is served", async ({ request }) => {
  const res = await request.get("/manifest.webmanifest");
  expect(res.ok()).toBe(true);
  expect((await res.json()).name).toBe("BoloGuru");
});
