import { expect, test, type Page } from "@playwright/test";
import { fillChildLogin, signInAsChild } from "./helpers";

// Phase 2, keyless: a text-mode lesson (SCN-MATH-01) and chapter test (SCN-TEST-01) through the
// real UI, API, engine and database; voice shows its disabled reason (DEP-03).

const PASSWORD = "e2e-password-123";

test.beforeEach(async ({ request }) => {
  const health = await (await request.get("/api/health")).json();
  test.skip(health.voice.configured, "keyless E2E: the stack has OPENAI_API_KEY set (see phase2.live.spec.ts)");
});

async function kidSession(page: Page, name: string): Promise<void> {
  await page.goto("/signup");
  await page.getByLabel("Email").fill(`e2e-${Date.now()}-${Math.random().toString(36).slice(2, 7)}@example.test`);
  await page.getByLabel(/Password/).fill(PASSWORD);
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

const status = (page: Page) => page.getByRole("status");
const log = (page: Page) => page.getByRole("list", { name: "Lesson" });

test("SCN-MATH-01 in text mode: misconception, worked example, recheck, reasoning, transfer", async ({ page }) => {
  await kidSession(page, "Asha E2E (synthetic)");
  await page.getByRole("link", { name: "Learn: Adding fractions with different denominators" }).click();
  await expect(page.getByText("Voice unavailable: OPENAI_API_KEY is not set on the server")).toBeVisible();
  await expect(page.getByRole("button", { name: "Talk instead (voice)" })).toBeDisabled();
  await expect(page.getByText("Text mode: type your answers")).toBeVisible();

  await page.getByRole("button", { name: "Start the lesson" }).click();
  await expect(log(page)).toContainText("Hello! Let's start today's lesson.");
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(log(page)).toContainText("What is 1/2 + 1/4?");
  await expect(log(page).getByText("Draft – not yet teacher-reviewed").first()).toBeVisible();

  await answer(page, "Two sixths");
  await expect(log(page).getByRole("region", { name: "Common mistake" })).toContainText("Added the numerators and the denominators");
  await expect(log(page).getByRole("region", { name: "Worked example" })).toContainText("1/2 = (1 × 2)/(2 × 2) = 2/4");

  await page.getByRole("button", { name: "Continue" }).click();
  await answer(page, "Three-fourths");
  await expect(log(page)).toContainText("That's right!");
  await expect(status(page)).toHaveText("Your turn: explain how you got it");

  await answer(page, "Half is two quarters, so two quarters and one quarter make three quarters");
  await expect(log(page)).toContainText("rubric grader disabled: OPENAI_API_KEY not set");
  // Phase 3 (ADR-0007): new practice items are the real recheck, then the transfer problem.
  await expect(log(page).getByRole("region", { name: "Practice" }).last()).toContainText("What is 1/2 + 1/3?");
  await answer(page, "5/6");
  await answer(page, "7/8");
  await expect(log(page).getByRole("region", { name: "New problem" })).toContainText("A water tank is 1/4 full");

  await answer(page, "11/12");
  await expect(log(page)).toContainText("Answers checked: 5, correct: 4");
  await expect(log(page)).toContainText("Mistakes we worked on: added denominators");
});

test("SCN-TEST-01 in text mode: 5 questions, confirmation, bas karo and resume at question 4", async ({ page }) => {
  await kidSession(page, "Ravi E2E (synthetic)");
  await page.getByRole("link", { name: "Chapter test" }).click();
  await page.getByRole("button", { name: "Start the chapter test" }).click();
  await expect(status(page)).toContainText("Question 1 of 5");

  await answer(page, "3/9");
  await expect(status(page)).toContainText("Question 2 of 5");
  await answer(page, "2/5");
  await expect(status(page)).toContainText("Question 3 of 5");

  // An ambiguous answer is confirmed before it is graded.
  await answer(page, "nau gyarah");
  await expect(log(page)).toContainText("Did you mean 9/11? Please say yes or no.");
  await page.getByRole("button", { name: "Yes", exact: true }).click();
  await expect(status(page)).toContainText("Question 4 of 5");

  // "Bas karo" mid-test writes a checkpoint.
  await answer(page, "bas karo");
  await expect(status(page)).toContainText("Lesson ended. Your place is saved.");

  await page.reload();
  await page.getByRole("button", { name: "Continue where I stopped (test question 4)" }).click();
  await expect(status(page)).toContainText("Question 4 of 5");
  await answer(page, "aadha");
  await expect(status(page)).toContainText("Question 5 of 5");
  await answer(page, "five sixths");
  await expect(log(page)).toContainText("Chapter test: 5 correct out of 5 (5 answered)");
});

test("lesson controls: pause blocks answers, resume restores, hint is refused in a test", async ({ page }) => {
  await kidSession(page, "Kabir E2E (synthetic)");
  await page.getByRole("link", { name: "Learn: Adding fractions with different denominators" }).click();
  await page.getByRole("button", { name: "Start the lesson" }).click();
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByRole("button", { name: "Pause" }).click();
  await expect(status(page)).toHaveText("Paused");
  await expect(page.getByLabel("Your answer")).toHaveCount(0);
  await page.getByRole("button", { name: "Resume" }).click();
  await expect(status(page)).toHaveText("Your turn: type your answer");
  await page.getByRole("button", { name: "Chapter test" }).click();
  await expect(page.getByRole("button", { name: "Hint" })).toBeDisabled();
});
