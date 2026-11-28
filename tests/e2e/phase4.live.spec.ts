import { readFileSync } from "node:fs";
import { expect, test, type Page } from "@playwright/test";
import { fillChildLogin, signInAsChild } from "./helpers";

// @live (make test-e2e-live): SCN-ENG-01 and SCN-SCI-01 by voice, with synthetic speech
// (OBS-04) mixed into the fake microphone when the tutor is listening (see phase2.live.spec.ts).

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
      const fake = await original(constraints);
      const ctx = new AudioContext({ sampleRate: 48000 });
      const dest = ctx.createMediaStreamDestination();
      ctx.createMediaStreamSource(fake).connect(dest);
      (window as unknown as { __say: (n: string) => Promise<number> }).__say = async (name: string) => {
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

async function kidSession(page: Page): Promise<void> {
  await page.goto("/signup");
  await page.getByLabel("Email").fill(`live4-${Date.now()}@example.test`);
  await page.getByLabel(/Password/).fill("e2e-password-123");
  await page.getByRole("button", { name: "Create account" }).click();
  await page.getByRole("button", { name: "I agree" }).click();
  await page.getByRole("link", { name: "Add a child" }).click();
  await page.getByLabel("Display name (synthetic)").fill("Live P4 (synthetic)");
  await page.getByLabel("Class").selectOption("6");
  await page.getByRole("checkbox", { name: "English" }).check();
  await page.getByLabel("Science").check();
  await page.getByLabel("Preferred language").selectOption("en-IN");
  await fillChildLogin(page);
  await page.getByRole("button", { name: "Create profile" }).click();
  await signInAsChild(page);
}

const log = (page: Page) => page.getByRole("list", { name: "Lesson" });

async function say(page: Page, clip: string): Promise<void> {
  await expect(page.locator('[data-voice-state="listening"]')).toBeVisible({ timeout: TURN });
  await page.evaluate((c) => (window as unknown as { __say: (n: string) => Promise<number> }).__say(c), clip);
}

test("@live SCN-ENG-01 by voice", async ({ page }) => {
  await kidSession(page);
  await page.getByRole("link", { name: "Learn: Past-time words with the simple past" }).click();
  await page.getByRole("button", { name: "Talk instead (voice)" }).click();
  await expect(log(page)).toContainText("Say this for yesterday", { timeout: TURN });
  await say(page, "yesterday_i_go");
  await expect(log(page)).toContainText("For yesterday, say 'went'. Try again.", { timeout: TURN });
  await say(page, "yesterday_i_went");
  await expect(log(page)).toContainText("That's right!", { timeout: TURN });
});

test("@live SCN-SCI-01 by voice", async ({ page }) => {
  await kidSession(page);
  await page.getByRole("link", { name: "Learn: What evaporation is" }).click();
  await page.getByRole("button", { name: "Talk instead (voice)" }).click();
  await expect(log(page)).toContainText("A wet cloth on the clothes line", { timeout: TURN });
  await say(page, "why_evaporate");
  await expect(log(page)).toContainText("Good question! Here is what our lesson says:", { timeout: TURN });
  await expect(log(page)).toContainText("Predict: your mother spreads wet clothes", { timeout: TURN });
  await say(page, "prediction_clothes");
  await expect(log(page)).toContainText("A wet cloth on the clothes line", { timeout: TURN });
});
