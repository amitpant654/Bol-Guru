import { defineConfig, devices } from "@playwright/test";

const BASE_URL = process.env.BASE_URL ?? "http://localhost:3000";
// Voice needs a secure context (VOICE-01). Inside compose the app is http://web:3000, which is
// not secure; http://localhost is. Chromium maps localhost to the web container for the projects
// that need the microphone path, so the page is a genuine secure context.
const WEB_HOST = new URL(BASE_URL).hostname;
const SECURE_URL = BASE_URL.replace(WEB_HOST, "localhost");
const MAP_LOCALHOST = WEB_HOST === "localhost" ? [] : [`--host-resolver-rules=MAP localhost ${WEB_HOST}`];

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
      grepInvert: /@live|@fault|@secure/,
      use: {
        ...devices["Desktop Chrome"],
        // CLAUDE.md §4: Chromium with a fake media device.
        launchOptions: {
          args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream"],
        },
      },
    },
    {
      // @fault (Phase 5): a secure context with a real permission prompt that is denied, so the
      // microphone-denied path (REL-01) runs; no provider is contacted.
      name: "fault",
      grep: /@fault/,
      use: {
        ...devices["Desktop Chrome"],
        baseURL: SECURE_URL,
        permissions: [],
        launchOptions: { args: ["--use-fake-device-for-media-stream", ...MAP_LOCALHOST] },
      },
    },
    {
      // @secure (Phase 7): a secure context (http://localhost mapped to the web container), for
      // the service worker and the CSP checks on the voice path.
      name: "secure",
      grep: /@secure/,
      use: {
        ...devices["Desktop Chrome"],
        baseURL: SECURE_URL,
        launchOptions: {
          args: ["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream", ...MAP_LOCALHOST],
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
        baseURL: SECURE_URL,
        launchOptions: {
          args: [
            "--use-fake-device-for-media-stream",
            "--use-fake-ui-for-media-stream",
            "--use-file-for-fake-audio-capture=/e2e/fixtures/audio/silence.wav",
            ...MAP_LOCALHOST,
            "--autoplay-policy=no-user-gesture-required",
          ],
        },
      },
    },
  ],
});
