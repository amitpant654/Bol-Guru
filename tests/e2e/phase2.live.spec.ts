import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";
import { fillChildLogin, signInAsChild } from "./helpers";

// @live: SCN-MATH-01 and SCN-TEST-01 by voice against the real provider (make test-e2e-live).
// Chromium runs with the fake media device and --use-file-for-fake-audio-capture=silence.wav.
// One looping file cannot be timed against the tutor's turns, so a test-only init script mixes
// the next synthetic clip (tests/e2e/fixtures/audio, OBS-04) into the fake mic when the page
// shows the tutor is listening for the expected answer.

const AUDIO = "/e2e/fixtures/audio";
const TURN = 90_000;

test.beforeEach(async ({ page, request }) => {
  const health = await (await request.get(`${process.env.BASE_URL ?? ""}/api/health`)).json();
  test.skip(!health.voice.configured, `live voice test not run: ${health.voice.reason}`);
  await page.route("**/__fixtures/*.wav", (route) =>
    route.fulfill({ contentType: "audio/wav", body: readFileSync(`${AUDIO}/${route.request().url().split("/").pop()}`) }),
  );
  await page.addInitScript(() => {
    const original = navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
    navigator.mediaDevices.getUserMedia = async (constraints) => {
      const fake = await original(constraints); // the --use-file-for-fake-audio-capture device
      const ctx = new AudioContext({ sampleRate: 48000 });
      const dest = ctx.createMediaStreamDestination();
      ctx.createMediaStreamSource(fake).connect(dest);
      (window as unknown as { __say: (name: string) => Promise<number> }).__say = async (name: string) => {
        const data = await (await fetch(`/__fixtures/${name}.wav`)).arrayBuffer();
        const buf = await ctx.decodeAudioData(data);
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

async function kidSession(page: Page, name: string): Promise<void> {
  await page.goto("/signup");
  await page.getByLabel("Email").fill(`live-${Date.now()}@example.test`);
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
}

const status = (page: Page) => page.getByRole("status");
const log = (page: Page) => page.getByRole("list", { name: "Lesson" });

/** Wait until the engine wants an answer and the tutor has stopped talking, then speak a clip. */
async function say(page: Page, clip: string): Promise<void> {
  await expect(status(page)).toContainText("Your turn", { timeout: TURN });
  await expect(page.locator('[data-voice-state="listening"]')).toBeVisible({ timeout: TURN });
  await page.evaluate((c) => (window as unknown as { __say: (n: string) => Promise<number> }).__say(c), clip);
}

test("@live SCN-MATH-01 by voice", async ({ page }) => {
  await kidSession(page, "Live Asha (synthetic)");
  await page.getByRole("link", { name: "Learn: Adding fractions with different denominators" }).click();
  await page.getByRole("button", { name: "Talk instead (voice)" }).click();
  await expect(page.getByText("Voice mode: talk with your tutor")).toBeVisible({ timeout: 30_000 });
  await expect(log(page)).toContainText("What is 1/2 + 1/4?", { timeout: TURN });

  await say(page, "two_sixths");
  await expect(log(page).getByRole("region", { name: "Common mistake" })).toBeVisible({ timeout: TURN });
  // Phase 3 viewer: the worked example's steps are highlighted as the tutor calls
  // set_authored_content_step (UX-01/05); the highlight moves past step 1.
  const viewer = page.getByRole("region", { name: "Lesson material" });
  await expect(viewer.locator('li[aria-current="step"]')).toBeVisible({ timeout: TURN });
  await expect(viewer.locator('li[aria-current="step"]')).not.toHaveText(/The denominators are 2 and 4/, { timeout: TURN });
  await say(page, "three_fourths");
  await expect(log(page)).toContainText("How did you get that?", { timeout: TURN });
  await say(page, "reasoning");
  await say(page, "five_sixths"); // new practice items (Phase 3)
  await say(page, "seven_eighths");
  await expect(log(page).getByRole("region", { name: "New problem" })).toBeVisible({ timeout: TURN });
  await say(page, "eleven_twelfths");
  await expect(log(page)).toContainText("Answers checked:", { timeout: TURN });
});

test("@live SCN-TEST-01 by voice: confirm, bas karo, resume", async ({ page }) => {
  await kidSession(page, "Live Ravi (synthetic)");
  await page.getByRole("link", { name: "Learn: Adding fractions with different denominators" }).click();
  await page.getByRole("button", { name: "Talk instead (voice)" }).click();
  await expect(log(page)).toContainText("What is 1/2 + 1/4?", { timeout: TURN });
  await say(page, "test_lo");
  await expect(status(page)).toContainText("Question 1 of 5", { timeout: TURN });
  await say(page, "three_ninths");
  await expect(status(page)).toContainText("Question 2 of 5", { timeout: TURN });
  await say(page, "two_fifths");
  await expect(status(page)).toContainText("Question 3 of 5", { timeout: TURN });
  await say(page, "nau_gyarah");
  await expect(log(page)).toContainText("Did you mean 9/11?", { timeout: TURN });
  await say(page, "haan");
  await expect(status(page)).toContainText("Question 4 of 5", { timeout: TURN });
  await say(page, "bas_karo");
  await expect(status(page)).toContainText("Lesson ended. Your place is saved.", { timeout: TURN });

  await page.reload();
  await page.getByRole("button", { name: "Talk instead (voice)" }).click();
  await expect(status(page)).toContainText("Question 4 of 5", { timeout: TURN });
  await say(page, "aadha");
  await expect(status(page)).toContainText("Question 5 of 5", { timeout: TURN });
  await say(page, "five_sixths");
  await expect(log(page)).toContainText("Chapter test:", { timeout: TURN });
});
