import { expect, type Page } from "@playwright/test";

// ADR-0012: children sign in with their own username and password (kid mode is gone).
export const CHILD_PASSWORD = "child-password-123";

/** On the Add-a-child form: fill the child's own sign-in with a unique username. */
export async function fillChildLogin(page: Page): Promise<string> {
  const username = `kid-${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`;
  await page.getByLabel(/Child's username/).fill(username);
  await page.getByLabel(/Child's password/).fill(CHILD_PASSWORD);
  return username;
}

/** From the guardian's child page: the guardian signs out and the child signs in on the Child
 * tab with their own credentials, landing on the child's lessons (replaces "Start session as"). */
export async function signInAsChild(page: Page): Promise<void> {
  await page.waitForURL(/\/parent\/children\/[0-9a-f-]{36}$/); // the new child's own page
  const childId = new URL(page.url()).pathname.split("/").pop();
  // In-page fetches: in the secure/fault projects only the browser can resolve localhost.
  const username = await page.evaluate(
    (id) => fetch(`/api/students/${id}`).then((r) => r.json()).then((b) => b.username as string),
    childId,
  );
  await page.evaluate(() => fetch("/api/auth/logout", { method: "POST" }));
  await page.goto("/login");
  await page.getByRole("button", { name: "Child" }).click();
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password").fill(CHILD_PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/student$/);
}
