import { defineConfig, devices } from "@playwright/test";

const BASE_URL = process.env.BASE_URL ?? "http://localhost:3000";

export default defineConfig({
  testDir: ".",
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: BASE_URL,
    trace: "retain-on-failure",
  },
  projects: [
    {
      name: "chromium",
      grepInvert: /@live/,
      use: {
        ...devices["Desktop Chrome"],
        // CLAUDE.md §4: Chromium with a fake media device.
        launchOptions: {
          args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"],
        },
      },
    },
    {
      // @live voice tests (make test-e2e-live): real provider, synthetic audio (OBS-04).
      name: "live",
      grep: /@live/,
      timeout: 6 * 60_000,
      use: {
        ...devices["Desktop Chrome"],
        launchOptions: {
          args: [
            "--use-fake-device-for-media-stream",
            "--use-fake-ui-for-media-stream",
            "--use-file-for-fake-audio-capture=/e2e/fixtures/audio/silence.wav",
            // The stack is served over plain http://web:3000 inside compose; WebRTC and the
            // microphone need a secure context (VOICE-01), so treat this test origin as secure.
            `--unsafely-treat-insecure-origin-as-secure=${BASE_URL}`,
            "--autoplay-policy=no-user-gesture-required",
          ],
        },
      },
    },
  ],
});
