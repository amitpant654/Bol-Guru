import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";
import { fillChildLogin, signInAsChild } from "./helpers";

// @live: SCN-PARENT-01 and SCN-PARENT-02 by voice against the real provider (make test-e2e-live).
// The guardian's questions are synthetic TTS clips (OBS-04, scripts/make_audio_fixtures.py
// PARENT_CLIPS) mixed into the fake mic by the same test-only init script as phase2.live.

const AUDIO = "/e2e/fixtures/audio";
const TURN = 90_000;
const PASSWORD = "e2e-password-123";

test.beforeEach(async ({ page, request }) => {
  const health = await (await request.get(`${process.env.BASE_URL ?? ""}/api/health`)).json();
  test.skip(!health.voice.configured, `live voice test not run: ${health.voice.reason}`);
  await page.route("**/__fixtures/*.wav", (route) =>
    route.fulfill({ contentType: "audio/wav", body: readFileSync(`${AUDIO}/${route.request().url().split("/").pop()}`) }),
  );
  await page.addInitScript(() => {
    const original = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
    navigator.mediaDevices.getUserMedia = async (constraints) => {
      const fake = await original(constraints);
      const ctx = new AudioContext({ sampleRate: 48000 });
      const dest = ctx.createMediaStreamDestination();
      ctx.createMediaStreamSource(fake).connect(dest);
      (window as unknown as { __say: (name: string) => Promise<number> }).__say = async (name: string) => {
        const buf = await ctx.decodeAudioData(await (await fetch(`/__fixtures/${name}.wav`)).arrayBuffer());
        const src = ctx.createBufferSource();
        src.buffer = buf;
        src.connect(dest);
        src.start();
        return buf.duration;
      };
      return dest.stream;
    };
  });
});

async function guardianWithChild(page: Page, name: string): Promise<{ email: string; childId: string }> {
  const email = `live-p6-${Date.now()}@example.test`;
  await page.goto("/signup");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel(/Password/).fill(PASSWORD);
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByRole("button", { name: "I agree" }).click();
  await page.getByRole("link", { name: "Add a child" }).click();
  await page.getByLabel("Display name (synthetic)").fill(name);
  await page.getByLabel("Class").selectOption("6");
  await page.getByLabel("Science").check();
  await page.getByLabel("Preferred language").selectOption("en-IN");
  await fillChildLogin(page);
  await page.getByRole("button", { name: "Create profile" }).click();
  await expect(page.getByRole("heading", { level: 1, name })).toBeVisible();
  return { email, childId: page.url().split("/").pop()! };
}

async function say(page: Page, clip: string): Promise<void> {
  await expect(page.locator('[data-voice-state="listening"]')).toBeVisible({ timeout: TURN });
  await page.evaluate((c) => (window as unknown as { __say: (n: string) => Promise<number> }).__say(c), clip);
}

async function startAssistant(page: Page, childId: string): Promise<void> {
  await page.goto(`/parent/children/${childId}/report`);
  await page.getByRole("button", { name: "Start voice assistant" }).click();
  await expect(page.getByRole("button", { name: "End voice" })).toBeVisible({ timeout: 30_000 });
}

test("@live SCN-PARENT-01 by voice: only report figures are spoken, same as the dashboard", async ({ page }) => {
  const { email, childId } = await guardianWithChild(page, "Live Parent Asha (synthetic)");
  await signInAsChild(page);
  await page.getByRole("link", { name: "Learn: Adding fractions with different denominators" }).click();
  await page.getByRole("button", { name: "Start the lesson" }).click();
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByLabel(/Your answer/).fill("two sixths");
  await page.getByRole("button", { name: "Send" }).click();
  await page.goto("/student");
  await page.getByRole("button", { name: "Sign out" }).click();
  await page.goto("/login");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();

  await startAssistant(page, childId);
  await say(page, "parent_maths_month");
  const caption = page.locator(".caption").filter({ hasText: /\d/ });
  await expect(caption).toBeVisible({ timeout: TURN });
  // Every number spoken is a report figure (RPT-03): the server flags any other on this page.
  await page.waitForTimeout(3000);
  await expect(page.getByText(/said a number that is not in the report/)).toHaveCount(0);
  const spoken = (await caption.innerText()).match(/\d+/g) ?? [];
  const table = await page.locator(".report-table").innerText();
  for (const n of spoken) expect(table).toContain(n);
});

test("@live SCN-PARENT-02 by voice: preview, spoken yes, saved", async ({ page }) => {
  const { childId } = await guardianWithChild(page, "Live Parent Kabir (synthetic)");
  await page.getByRole("button", { name: "Add session" }).click();
  const slot = page.locator(".slot").first();
  await slot.getByLabel("Day").selectOption("2");
  await slot.getByLabel("Start").fill("17:00");
  await slot.getByLabel("Subject").selectOption("science");
  await page.getByRole("button", { name: "Save schedule" }).click();
  await expect(page.getByText("Schedule saved.")).toBeVisible();

  await startAssistant(page, childId);
  await say(page, "parent_move_science");
  const card = page.getByRole("region", { name: /Schedule change for/ });
  await expect(card).toContainText("Wednesday 19:00", { timeout: TURN });
  await expect(card).toContainText("Not saved yet");
  // Nothing has changed before the guardian says yes.
  let saved = await (await page.request.get(`/api/students/${childId}`)).json();
  expect(saved.schedule.map((s: { start: string }) => s.start)).toEqual(["17:00:00"]);
  await say(page, "parent_yes");
  await expect(card).toContainText("Saved.", { timeout: TURN });
  saved = await (await page.request.get(`/api/students/${childId}`)).json();
  expect(saved.schedule.map((s: { start: string }) => s.start)).toEqual(["19:00:00"]);
});
