import { expect, test, type Page } from "@playwright/test";
import { fillChildLogin, signInAsChild } from "./helpers";

const PASSWORD = "e2e-password-123";
const DEMO_PASSWORD = process.env.DEMO_PASSWORD ?? "bologuru-demo";

async function signUp(page: Page): Promise<void> {
  await page.goto("/signup");
  await page.getByLabel("Email").fill(`e2e-${Date.now()}-${Math.random().toString(36).slice(2, 7)}@example.test`);
  await page.getByLabel(/Password/).fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/consent$/);
  await page.getByRole("button", { name: "I agree" }).click();
  await expect(page).toHaveURL(/\/parent$/);
}

async function addChild(page: Page, name: string): Promise<void> {
  await page.getByRole("link", { name: "Add a child" }).click();
  await page.getByLabel("Display name (synthetic)").fill(name);
  await page.getByLabel("Class").selectOption("6");
  await page.getByLabel("Science").check();
  await page.getByLabel("Preferred language").selectOption("hi-IN");
  await fillChildLogin(page);
  await page.getByRole("button", { name: "Create profile" }).click();
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
}

test("guardian signs up, consents, adds a child and sets a schedule", async ({ page }) => {
  await signUp(page);
  await addChild(page, "Meera (synthetic)");

  await page.getByRole("button", { name: "Add session" }).click();
  const slot = page.locator(".slot").first();
  await slot.getByLabel("Day").selectOption("2");
  await slot.getByLabel("Start").fill("19:30");
  await slot.getByLabel("Subject").selectOption("science");
  await page.getByRole("button", { name: "Save schedule" }).click();
  await expect(page.getByText("Schedule saved.")).toBeVisible();

  await page.reload(); // persisted, not just client state
  const saved = page.locator(".slot").first();
  await expect(saved.getByLabel("Day")).toHaveValue("2");
  await expect(saved.getByLabel("Start")).toHaveValue("19:30");
  await expect(saved.getByLabel("Subject")).toHaveValue("science");
  await page.goto("/parent");
  await expect(page.getByText(/Class 6 · mathematics, science · 1 weekly session/)).toBeVisible();
});

test("a child signs in with their own login and sees only their lessons (ADR-0012)", async ({ page }) => {
  await signUp(page);
  await addChild(page, "Ishaan (synthetic)");
  await signInAsChild(page);
  await expect(page).toHaveURL(/\/student$/);
  await expect(page.getByRole("heading", { name: "Namaste, Ishaan (synthetic)!" })).toBeVisible();
  await page.getByRole("button", { name: /तुल्य भिन्न/ }).click();
  await expect(page.getByText("Draft – not yet teacher-reviewed").first()).toBeVisible();

  const api = await page.request.get("/api/students");
  expect(api.status()).toBe(403);
  await page.goto("/parent");
  await expect(page).toHaveURL(/\/student$/); // the child cannot reach parent pages
});

test("reviewer compares locales and approves a block, with an audit trail", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email").fill("reviewer@demo.bologuru.test");
  await page.getByLabel("Password").fill(DEMO_PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/review$/);

  await page.goto(`/review/${encodeURIComponent("math.c6.fractions.o3-add-unlike.step-1")}`);
  const en = page.getByRole("region", { name: "en-IN variant" });
  const hi = page.getByRole("region", { name: "hi-IN variant" });
  await expect(hi.getByText("Needs native Hindi review")).toBeVisible();

  // Reject, then approve: repeatable on a long-lived stack regardless of earlier runs.
  await en.getByRole("button", { name: "Reject en-IN" }).click();
  await expect(en.locator(".badge.status-rejected")).toHaveText("rejected");
  await en.getByLabel("Note (optional)").fill("Checked against the chapter (e2e)");
  await en.getByRole("button", { name: "Approve en-IN" }).click();
  await expect(en.locator(".badge.status-approved")).toHaveText("approved");
  await expect(page.getByText(/reviewer content.approved \(en-IN: rejected → approved\)/).first()).toBeVisible();
});

test("demo guardian signs in straight to the children list", async ({ page }) => {
  await page.goto("/login");
  await page.getByLabel("Email").fill("guardian@demo.bologuru.test");
  await page.getByLabel("Password").fill(DEMO_PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/parent$/);
  await expect(page.getByRole("link", { name: "Asha (synthetic)" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Kabir (synthetic)" })).toBeVisible();
});

test("the sign-in page lists the synthetic demo logins and one click fills them in", async ({ page }) => {
  await page.goto("/login");
  const demo = page.getByRole("region", { name: "Demo accounts" });
  await expect(demo).toContainText("guardian@demo.bologuru.test");
  await expect(demo).toContainText("reviewer@demo.bologuru.test");
  await expect(demo).toContainText("admin@demo.bologuru.test");
  await expect(demo).toContainText(DEMO_PASSWORD);
  await demo.getByRole("button", { name: "Use guardian" }).click();
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/parent$/);
});

test("the demo child signs in on the Child tab", async ({ page }) => {
  await page.goto("/login");
  await page.getByRole("region", { name: "Demo accounts" }).getByRole("button", { name: "Use asha-demo" }).click();
  await expect(page.getByLabel("Username")).toHaveValue("asha-demo");
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/student$/);
  await expect(page.getByRole("heading", { name: "Namaste, Asha (synthetic)!" })).toBeVisible();
});
