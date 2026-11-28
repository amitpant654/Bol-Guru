import { expect, test, type Page } from "@playwright/test";
import { fillChildLogin, signInAsChild } from "./helpers";

// Phase 5, keyless: REL-01 messages (mic denied, insecure page) with text mode always offered,
// and a language switch that keeps the exact position (SCN-LANG-01).

async function kidSession(page: Page, name: string): Promise<void> {
  await page.goto("/signup");
  await page.getByLabel("Email").fill(`p5-${Date.now()}-${Math.random().toString(36).slice(2, 7)}@example.test`);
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

/** Test-only: report voice as configured so the browser-side checks run (no provider call). */
async function pretendVoiceConfigured(page: Page): Promise<void> {
  await page.route("**/api/health", async (route) => {
    // The test runner (not the browser) fetches: use the real web host, not the mapped localhost.
    const real = new URL(route.request().url());
    const base = new URL(process.env.BASE_URL ?? "http://localhost:3000");
    real.hostname = base.hostname;
    real.port = base.port;
    const res = await route.fetch({ url: real.toString() });
    const body = await res.json();
    body.voice = { configured: true, reason: null };
    await route.fulfill({ response: res, json: body });
  });
}

async function openLesson(page: Page): Promise<void> {
  await page.getByRole("link", { name: "Learn: Adding fractions with different denominators" }).click();
}

test("@fault mic denied: honest message, and the lesson continues in text mode", async ({ page }) => {
  await kidSession(page, "Mic P5 (synthetic)");
  await pretendVoiceConfigured(page);
  await openLesson(page);
  await page.getByRole("button", { name: "Talk instead (voice)" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "Microphone permission was denied" })).toContainText(
    "You can keep learning in text mode.",
  );
  await expect(page.getByText("Text mode: type your answers")).toBeVisible();
  await page.getByRole("button", { name: "Start the lesson" }).click();
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByLabel("Your answer").fill("3/4");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByRole("list", { name: "Lesson" })).toContainText("That's right!");
});

test("insecure page: voice explains why it can't start, text mode stays", async ({ page }) => {
  await kidSession(page, "Http P5 (synthetic)");
  await pretendVoiceConfigured(page);
  await openLesson(page);
  await page.getByRole("button", { name: "Talk instead (voice)" }).click();
  await expect(page.getByRole("alert").filter({ hasText: "secure" })).toContainText(
    "Voice needs a secure (https or localhost) page. You can keep learning in text mode.",
  );
  await expect(page.getByRole("button", { name: "Start the lesson" })).toBeEnabled();
});

test("SCN-LANG-01: switching to Hindi keeps the same question and state", async ({ page }) => {
  await kidSession(page, "Lang P5 (synthetic)");
  await openLesson(page);
  await page.getByRole("button", { name: "Start the lesson" }).click();
  await page.getByRole("button", { name: "Continue" }).click();
  const log = page.getByRole("list", { name: "Lesson" });
  await expect(log).toContainText("What is 1/2 + 1/4?");
  await page.getByRole("group", { name: "Lesson language" }).getByRole("button", { name: "हिन्दी" }).click();
  await expect(log).toContainText("आधा (1/2) + एक चौथाई (1/4) कितना होगा?");
  await expect(page.getByRole("status")).toHaveText("Your turn: type your answer");
  await page.getByLabel("Your answer").fill("teen chauthai");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(log).toContainText("बिल्कुल सही!");
  // A planned language is declined honestly, with an offer, and nothing changes.
  await page.getByLabel("Your answer").fill("Marathi mein padhao");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(log).toContainText("मैं अभी मराठी में नहीं पढ़ा सकता");
});
