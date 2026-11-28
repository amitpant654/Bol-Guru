import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";
import { fillChildLogin, signInAsChild } from "./helpers";

// Phase 7 (ADR-0011): security headers, a CSP that the real pages never violate, a service
// worker that caches no API or page response, and WCAG 2.1 AA checks (UX-04).

const PASSWORD = "e2e-password-123";
const DEMO_PASSWORD = process.env.DEMO_PASSWORD ?? "bologuru-demo";

/** Collect CSP violations reported by the browser (event + console). */
async function watchCsp(page: Page): Promise<string[]> {
  const seen: string[] = [];
  page.on("console", (m) => {
    if (/Content Security Policy/i.test(m.text())) seen.push(m.text());
  });
  await page.addInitScript(() => {
    document.addEventListener("securitypolicyviolation", (e) => {
      (window as unknown as { __csp: string[] }).__csp ??= [];
      (window as unknown as { __csp: string[] }).__csp.push(`${e.violatedDirective} ${e.blockedURI}`);
    });
  });
  return seen;
}

async function cspEvents(page: Page): Promise<string[]> {
  return page.evaluate(() => (window as unknown as { __csp?: string[] }).__csp ?? []);
}

async function guardianWithChild(page: Page): Promise<string> {
  await page.goto("/signup");
  await page.getByLabel("Email").fill(`sec-${Date.now()}-${Math.random().toString(36).slice(2, 7)}@example.test`);
  await page.getByLabel(/Password/).fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByRole("button", { name: "I agree" }).click();
  await page.getByRole("link", { name: "Add a child" }).click();
  await page.getByLabel("Display name (synthetic)").fill("Sec Child (synthetic)");
  await page.getByLabel("Class").selectOption("6");
  await page.getByLabel("Preferred language").selectOption("en-IN");
  await fillChildLogin(page);
  await page.getByRole("button", { name: "Create profile" }).click();
  await expect(page.getByRole("heading", { level: 1, name: "Sec Child (synthetic)" })).toBeVisible();
  return page.url().split("/").pop()!;
}

test("pages send a nonce CSP and the hardening headers; API responses are never cached", async ({ request }) => {
  const r = await request.get("/login");
  const h = r.headers();
  expect(h["content-security-policy"]).toMatch(/script-src 'self' 'nonce-[A-Za-z0-9+/=]+' 'strict-dynamic'/);
  expect(h["content-security-policy"]).toContain("frame-ancestors 'none'");
  expect(h["content-security-policy"]).toContain("connect-src 'self'");
  expect(h["content-security-policy"]).not.toContain("unsafe-inline");
  expect(h["x-frame-options"]).toBe("DENY");
  expect(h["x-content-type-options"]).toBe("nosniff");
  expect(h["referrer-policy"]).toBe("same-origin");
  expect(h["permissions-policy"]).toContain("microphone=(self)");
  const again = (await request.get("/login")).headers()["content-security-policy"];
  expect(again).not.toBe(h["content-security-policy"]); // a fresh nonce per response
  const api = (await request.get("/api/health")).headers();
  expect(api["cache-control"]).toBe("no-store");
  expect(api["x-content-type-options"]).toBe("nosniff");
});

test("no CSP violations across the guardian, report, lesson and reviewer pages", async ({ page, browser }) => {
  const seen = await watchCsp(page);
  const child = await guardianWithChild(page);
  await page.goto(`/parent/children/${child}/report`);
  await expect(page.getByRole("heading", { name: /Progress:/ })).toBeVisible();
  await expect(page.locator(".meter").first()).toBeVisible();
  expect(await cspEvents(page)).toEqual([]);
  await page.goto(`/parent/children/${child}`);
  await signInAsChild(page);
  await page.getByRole("link", { name: "Learn: Adding fractions with different denominators" }).click();
  await page.getByRole("button", { name: "Start the lesson" }).click();
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByLabel(/Your answer/).fill("two sixths");
  await page.getByRole("button", { name: "Send" }).click();
  await expect(page.getByRole("region", { name: "Lesson material" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Lesson material" }).getByRole("img").first()).toBeVisible(); // SVG illustration
  expect(await cspEvents(page)).toEqual([]);
  const reviewer = await browser.newPage();
  const seenReviewer = await watchCsp(reviewer);
  await reviewer.goto("/login");
  await reviewer.getByLabel("Email").fill("reviewer@demo.bologuru.test");
  await reviewer.getByLabel("Password").fill(DEMO_PASSWORD);
  await reviewer.getByRole("button", { name: "Sign in" }).click();
  await expect(reviewer).toHaveURL(/\/review$/);
  expect(await cspEvents(reviewer)).toEqual([]);
  expect([...seen, ...seenReviewer]).toEqual([]);
  await reviewer.close();
});

test("@secure the service worker caches only static assets, never API responses or pages", async ({ page }) => {
  const seen = await watchCsp(page);
  const child = await guardianWithChild(page);
  await page.evaluate(() => navigator.serviceWorker.ready.then(() => true));
  await page.reload(); // now controlled by the worker
  await page.goto(`/parent/children/${child}/report`);
  await expect(page.locator(".meter").first()).toBeVisible();
  // An in-page fetch goes through the worker, as the dashboard's own calls do.
  expect(await page.evaluate((u) => fetch(u).then((r) => r.status), `/api/students/${child}/report`)).toBe(200);
  const cached = await page.evaluate(async () => {
    const out: string[] = [];
    for (const name of await caches.keys()) {
      for (const req of await (await caches.open(name)).keys()) out.push(new URL(req.url).pathname);
    }
    return out;
  });
  expect(cached.length).toBeGreaterThan(0); // static assets were cached
  for (const path of cached) expect(path).toMatch(/^\/(_next\/static\/|icon-\d+\.png$)/);
  expect(cached.some((p) => p.startsWith("/api"))).toBe(false);
  // The voice panel renders under the CSP in a secure context (mic path allowed by policy).
  await expect(page.getByText(/Voice unavailable|Start voice assistant/)).toBeVisible();
  expect(await cspEvents(page)).toEqual([]);
  expect(seen).toEqual([]);
});

test("UX-04: WCAG 2.1 AA checks pass on the main pages", async ({ page }) => {
  const scan = async (label: string) => {
    const result = await new AxeBuilder({ page }).withTags(["wcag2a", "wcag2aa", "wcag21aa"]).analyze();
    expect(result.violations.map((v) => `${label}: ${v.id} (${v.nodes.length})`)).toEqual([]);
  };
  await page.goto("/");
  await expect(page.getByRole("heading").first()).toBeVisible();
  await scan("status");
  await page.goto("/login");
  await scan("login");
  const child = await guardianWithChild(page);
  await scan("child profile");
  await page.goto("/parent");
  await scan("parent");
  await page.goto(`/parent/children/${child}/report`);
  await expect(page.locator(".meter").first()).toBeVisible();
  await scan("report");
  await page.goto(`/parent/children/${child}`);
  await signInAsChild(page);
  await scan("student home");
  await page.getByRole("link", { name: "Learn: Adding fractions with different denominators" }).click();
  await page.getByRole("button", { name: "Start the lesson" }).click();
  await page.getByRole("button", { name: "Continue" }).click();
  await scan("lesson");
});
