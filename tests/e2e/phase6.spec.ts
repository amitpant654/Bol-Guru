import { expect, test, type Page } from "@playwright/test";
import { fillChildLogin, signInAsChild } from "./helpers";

// Phase 6, keyless: the parent dashboard (RPT-01/02). Empty states say "No data yet", figures
// after a real text lesson match the API exactly, and another family's child is not found.

const PASSWORD = "e2e-password-123";

test.beforeEach(async ({ request }) => {
  const health = await (await request.get("/api/health")).json();
  test.skip(health.voice.configured, "keyless E2E: the stack has OPENAI_API_KEY set (see phase6.live.spec.ts)");
});

async function guardianWithChild(page: Page, name: string): Promise<{ email: string; childId: string }> {
  const email = `p6-${Date.now()}-${Math.random().toString(36).slice(2, 7)}@example.test`;
  await page.goto("/signup");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel(/Password/).fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByRole("button", { name: "I agree" }).click();
  await page.getByRole("link", { name: "Add a child" }).click();
  await page.getByLabel("Display name (synthetic)").fill(name);
  await page.getByLabel("Class").selectOption("6");
  await page.getByLabel("Preferred language").selectOption("en-IN");
  await fillChildLogin(page);
  await page.getByRole("button", { name: "Create profile" }).click();
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
  const childId = page.url().split("/").pop()!;
  return { email, childId };
}

async function signIn(page: Page, email: string): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/parent$/);
}

type Fig = { key: string; numerator: number; denominator: number; percent: number | null };

test("a new child's dashboard says no data yet, never 0%, and voice states why it is off", async ({ page }) => {
  await guardianWithChild(page, "Ravi P6 (synthetic)");
  await page.getByRole("link", { name: "Progress report and voice assistant" }).click();
  await expect(page.getByRole("heading", { name: "Progress: Ravi P6 (synthetic)" })).toBeVisible();
  const scores = page.getByRole("region", { name: "Scores" });
  await expect(scores.getByText("No data yet").first()).toBeVisible();
  await expect(page.getByRole("region", { name: "Misconceptions" })).toContainText("No data yet");
  await expect(page.getByRole("region", { name: "Consistency and revision" })).toContainText("No data yet");
  await expect(page.locator("body")).not.toContainText("NaN");
  await expect(page.getByText("Voice unavailable: OPENAI_API_KEY is not set on the server")).toBeVisible();
});

test("after a text lesson, every dashboard figure equals the report API (RPT-02)", async ({ page }) => {
  const { email, childId } = await guardianWithChild(page, "Isha P6 (synthetic)");
  await signInAsChild(page);
  await expect(page).toHaveURL(/\/student$/);
  await page.getByRole("link", { name: "Learn: Adding fractions with different denominators" }).click();
  await page.getByRole("button", { name: "Start the lesson" }).click();
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByLabel(/Your answer/).fill("two sixths"); // the added_denominators misconception
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByRole("region", { name: "Lesson material" })).toBeVisible(); // remediation shown: graded
  await page.goto("/student");
  await page.getByRole("button", { name: "Sign out" }).click();
  await signIn(page, email);

  await page.goto(`/parent/children/${childId}/report`);
  await page.getByLabel("Subject").selectOption("mathematics");
  const table = page.locator(".report-table");
  await expect(table.locator('tr[data-key="misconception:added_denominators"]')).toBeAttached();
  const today = await page.evaluate(() =>
    new Intl.DateTimeFormat("en-CA", { timeZone: "Asia/Kolkata", year: "numeric", month: "2-digit", day: "2-digit" }).format(new Date()),
  );
  const api = await (
    await page.request.get(`/api/students/${childId}/report?subject=mathematics&start=${today.slice(0, 8)}01&end=${today}`)
  ).json();
  const figures = api.figures as Fig[];
  expect(figures.find((f) => f.key === "score")).toMatchObject({ numerator: 0, denominator: 1, percent: 0 });
  for (const f of figures) {
    const cells = table.locator(`tr[data-key="${f.key}"] td`);
    await expect(cells.nth(0)).toHaveText(String(f.numerator));
    await expect(cells.nth(1)).toHaveText(String(f.denominator));
    await expect(cells.nth(2)).toHaveText(f.percent === null ? "No data yet" : `${f.percent}%`);
  }
  await expect(page.getByRole("img", { name: /Misconception: .*: 1 of 1 \(100%\)/ })).toBeVisible();
});

test("another family's child: the dashboard says not found and the API returns 404", async ({ page, browser }) => {
  const { childId } = await guardianWithChild(page, "Tara P6 (synthetic)");
  const other = await browser.newPage();
  await guardianWithChild(other, "Other P6 (synthetic)");
  await other.goto(`/parent/children/${childId}/report`);
  await expect(other.locator("p.error")).toHaveText("Not found");
  await expect(other.locator("body")).not.toContainText("Tara P6");
  expect((await other.request.get(`/api/students/${childId}/report`)).status()).toBe(404);
  expect((await other.request.get(`/api/students/${childId}/schedule-preview`)).status()).toBe(404);
  await other.close();
});
