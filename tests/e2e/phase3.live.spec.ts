import { expect, test, type Page } from "@playwright/test";
import { fillChildLogin, signInAsChild } from "./helpers";

// @live (make test-e2e-live): SCN-MATH-01 in text mode with the real rubric grader
// (OPENAI_GRADER_MODEL) -> the progress page records Mastered (ENG-04).

test.beforeEach(async ({ request }) => {
  const health = await (await request.get(`${process.env.BASE_URL ?? ""}/api/health`)).json();
  test.skip(!health.voice.configured, `live test not run: ${health.voice.reason}`);
});

async function answer(page: Page, text: string): Promise<void> {
  await page.getByLabel(/Your answer|How did you get it\?/).fill(text);
  await page.getByRole("button", { name: "Send" }).click();
}

test("@live SCN-MATH-01 with the real rubric grader is mastered", async ({ page }) => {
  await page.goto("/signup");
  await page.getByLabel("Email").fill(`live3-${Date.now()}@example.test`);
  await page.getByLabel(/Password/).fill("e2e-password-123");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByRole("button", { name: "I agree" }).click();
  await page.getByRole("link", { name: "Add a child" }).click();
  await page.getByLabel("Display name (synthetic)").fill("Live P3 (synthetic)");
  await page.getByLabel("Class").selectOption("6");
  await page.getByLabel("Preferred language").selectOption("en-IN");
  await fillChildLogin(page);
  await page.getByRole("button", { name: "Create profile" }).click();
  await signInAsChild(page);
  await page.getByRole("link", { name: "Learn: Adding fractions with different denominators" }).click();
  await page.getByRole("button", { name: "Start the lesson" }).click();
  await page.getByRole("button", { name: "Continue" }).click();
  await answer(page, "two sixths");
  await page.getByRole("button", { name: "Continue" }).click();
  await answer(page, "three fourths");
  await answer(page, "I made the denominators the same: one half is two quarters, so two quarters plus one quarter is three quarters.");
  await answer(page, "5/6");
  await answer(page, "7/8");
  await answer(page, "11/12");
  await page.goto("/student/progress");
  await expect(page.getByRole("row", { name: /Adding fractions with different denominators/ })).toContainText("Mastered:", { timeout: 30_000 });
});
