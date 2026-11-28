import { expect, test, type Page } from "@playwright/test";
import { fillChildLogin, signInAsChild } from "./helpers";

// Phase 3, keyless: remediation with the authored viewer (illustration + step highlights),
// recheck, reasoning, new practice, transfer, then an honest progress page; and gap routing.

test.beforeEach(async ({ request }) => {
  const health = await (await request.get("/api/health")).json();
  test.skip(health.voice.configured, "keyless E2E: the stack has OPENAI_API_KEY set (see phase3.live.spec.ts)");
});

async function kidSession(page: Page, name: string): Promise<void> {
  await page.goto("/signup");
  await page.getByLabel("Email").fill(`p3-${Date.now()}-${Math.random().toString(36).slice(2, 7)}@example.test`);
  await page.getByLabel(/Password/).fill("e2e-password-123");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByRole("button", { name: "I agree" }).click();
  await page.getByRole("link", { name: "Add a child" }).click();
  await page.getByLabel("Display name (synthetic)").fill(name);
  await page.getByLabel("Class").selectOption("6");
  await page.getByLabel("Preferred language").selectOption("en-IN");
  await fillChildLogin(page);
  await page.getByRole("button", { name: "Create profile" }).click();
  await signInAsChild(page);
  await expect(page).toHaveURL(/\/student$/);
}

async function answer(page: Page, text: string): Promise<void> {
  await page.getByLabel(/Your answer|How did you get it\?/).fill(text);
  await page.getByRole("button", { name: "Send" }).click();
}

const viewer = (page: Page) => page.getByRole("region", { name: "Lesson material" });
const log = (page: Page) => page.getByRole("list", { name: "Lesson" });
const current = (page: Page) => viewer(page).locator('li[aria-current="step"]');

test("SCN-MATH-01 complete in text mode: viewer, highlights, recheck, practice, transfer, progress", async ({ page }) => {
  await kidSession(page, "Meera P3 (synthetic)");
  await page.getByRole("link", { name: "Learn: Adding fractions with different denominators" }).click();
  await page.getByRole("button", { name: "Start the lesson" }).click();
  await page.getByRole("button", { name: "Continue" }).click();

  await answer(page, "two sixths");
  // The viewer shows the authored worked example with its static illustration.
  await expect(viewer(page).getByRole("img", { name: /Bars cut into quarters/ })).toBeVisible();
  await expect(current(page)).toHaveText("The denominators are 2 and 4. 4 is a multiple of 2, so use 4 as the common denominator.");
  // "Next step" moves the highlight, one step at a time, through the same engine event as voice.
  await viewer(page).getByRole("button", { name: "Next step" }).click();
  await expect(current(page)).toHaveText("Rewrite 1/2 in quarters: 1/2 = (1 × 2)/(2 × 2) = 2/4.");
  await expect(viewer(page).locator(".caption").first()).toContainText("Rewrite 1/2 in quarters");
  await viewer(page).getByRole("button", { name: "Next step" }).click();
  await expect(current(page)).toHaveText("Now add same-size pieces: 2/4 + 1/4 = 3/4.");

  await page.getByRole("button", { name: "Continue" }).click();
  await answer(page, "three fourths"); // the recheck (same question)
  await answer(page, "Half is two quarters, plus one quarter is three quarters");
  await answer(page, "5/6"); // new item: the real recheck
  await answer(page, "seven eighths");
  await answer(page, "11/12"); // transfer
  await expect(log(page)).toContainText("Covered 2 of 8 lesson blocks");
  await expect(log(page)).toContainText("Not mastered yet: practice 2/2 ✓, explanation not checked (no grader), new problem solved without hints ✓");

  await page.goto("/student/progress");
  const row = page.getByRole("row", { name: /Adding fractions with different denominators/ });
  await expect(row).toContainText("Covered 2 of 8 lesson blocks");
  await expect(row).toContainText("Not mastered yet");
  await expect(page.getByRole("row", { name: /Equivalent fractions/ })).toContainText("Covered 0 of");
});

test("gap routing: a numerator-scaling mistake sends the child to equivalent fractions first, then back", async ({ page }) => {
  await kidSession(page, "Arjun P3 (synthetic)");
  await page.getByRole("link", { name: "Learn: Adding fractions with different denominators" }).click();
  await page.getByRole("button", { name: "Start the lesson" }).click();
  await page.getByRole("button", { name: "Continue" }).click();
  await answer(page, "2/4");
  const route = page.getByRole("region", { name: "Practise first" });
  await expect(route).toBeVisible();
  await route.getByRole("link", { name: "Practise the earlier skill first" }).click();
  await expect(page).toHaveURL(/o1-equivalent\.lesson\?return=/);
  await page.getByRole("button", { name: "Start the lesson" }).click();
  await expect(page.getByRole("status")).toContainText("Press Continue");

  await page.goto(`/student/lesson/${encodeURIComponent("math.c6.fractions.o3-add-unlike.lesson")}`);
  await page.getByRole("button", { name: /Continue where I stopped/ }).click();
  await expect(log(page)).toContainText("What is 1/2 + 1/4?"); // the same question, re-asked
});
