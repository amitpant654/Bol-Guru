import { expect, test, type Page } from "@playwright/test";
import { fillChildLogin, signInAsChild } from "./helpers";

// Phase 4, keyless: English SCN-ENG-01 and Science SCN-SCI-01 in text mode (ADR-0008).

test.beforeEach(async ({ request }) => {
  const health = await (await request.get("/api/health")).json();
  test.skip(health.voice.configured, "keyless E2E: the stack has OPENAI_API_KEY set (see phase4.live.spec.ts)");
});

async function kidSession(page: Page, name: string): Promise<void> {
  await page.goto("/signup");
  await page.getByLabel("Email").fill(`p4-${Date.now()}-${Math.random().toString(36).slice(2, 7)}@example.test`);
  await page.getByLabel(/Password/).fill("e2e-password-123");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByRole("button", { name: "I agree" }).click();
  await page.getByRole("link", { name: "Add a child" }).click();
  await page.getByLabel("Display name (synthetic)").fill(name);
  await page.getByLabel("Class").selectOption("6");
  await page.getByRole("checkbox", { name: "English" }).check();
  await page.getByLabel("Science").check();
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

const log = (page: Page) => page.getByRole("list", { name: "Lesson" });

test("SCN-ENG-01 in text mode: 'Yesterday I go to school' is corrected, then accepted", async ({ page }) => {
  await kidSession(page, "Zoya P4 (synthetic)");
  await page.getByRole("link", { name: "Learn: Past-time words with the simple past" }).click();
  await page.getByRole("button", { name: "Start the lesson" }).click();
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(log(page)).toContainText("Say this for yesterday: 'I go to school.'");
  await answer(page, "Yesterday I go to school.");
  await expect(log(page)).toContainText("For yesterday, say 'went'. Try again.");
  await expect(log(page).getByRole("region", { name: "Common mistake" })).toContainText("Kept the present form with a past-time word");
  await page.getByRole("button", { name: "Continue" }).click();
  await answer(page, "Yesterday I went to school.");
  await expect(log(page)).toContainText("That's right!");
});

test("SCN-SCI-01 in text mode: a doubt answered from the lesson, a prediction, and an honest gap", async ({ page }) => {
  await kidSession(page, "Dev P4 (synthetic)");
  await page.getByRole("link", { name: "Learn: What evaporation is" }).click();
  await page.getByRole("button", { name: "Start the lesson" }).click();
  await page.getByRole("button", { name: "Continue" }).click();
  await expect(log(page)).toContainText("A wet cloth on the clothes line becomes dry");

  await page.getByLabel("Ask a question about this lesson").fill("Why does water evaporate?");
  await page.getByRole("button", { name: "Ask" }).click();
  await expect(log(page)).toContainText("Good question! Here is what our lesson says:");
  await expect(log(page).getByRole("region", { name: "Explanation" }).last()).toContainText("Water's disappearing act");
  const predict = log(page).getByRole("region", { name: "New problem" }).last();
  await expect(predict).toContainText("Predict: your mother spreads wet clothes");
  await expect(predict).toContainText("Answer checker unavailable (OPENAI_API_KEY not set)");

  await answer(page, "Yes, the water goes into the air as vapour");
  await expect(log(page)).toContainText("Your answer is saved. It could not be checked right now");
  await expect(page.getByRole("status")).toHaveText("Your turn: type your answer"); // back to the lesson

  await page.getByLabel("Ask a question about this lesson").fill("Why is the sky blue?");
  await page.getByRole("button", { name: "Ask" }).click();
  await expect(log(page)).toContainText("I don't have a reviewed lesson on that yet. I've noted your question for our teachers.");
});
