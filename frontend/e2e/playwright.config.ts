import { defineConfig, devices } from "@playwright/test";

/**
 * Browser test of the pilot's core flow, against the real stack.
 *
 * Starts (or, locally, attaches to) the API on SQLite and the Next.js app. There is no LLM key,
 * no Redis, no SMTP: the product's deterministic paths answer, and the e-mail outbox is read, not
 * delivered. One worker, Chromium only: the journey is one story told in order.
 *
 * CI builds the frontend first (`npm run build`) and runs `next start`; locally `next dev` is used
 * unless E2E_FRONTEND_MODE=start. E2E_REUSE=1 attaches to servers that are already up.
 */
// The journey's simulated instant, one value for the APIs (start_backend.py), the probe, the fixtures and the
// browser clock (support/fixtures.ts E2E_NOW). A Wednesday 10:00 UTC: away from the Monday scheduler window,
// the month end and the UTC/Istanbul midnight. Override it to replay a run on another day.
process.env.E2E_CLOCK_INSTANT ??= "2026-11-25T10:00:00Z";

// Ports default to 3000 / 8000 / 8001 / 8099; several runs on one machine pick their own with E2E_WEB_PORT,
// E2E_API_BASE_PORT (the model-backed API takes the next one) and E2E_LLM_PORT.
const WEB_PORT = Number(process.env.E2E_WEB_PORT ?? 3000);
const API_PORT = Number(process.env.E2E_API_BASE_PORT ?? 8000);
const MODEL_API_PORT = API_PORT + 1;
const LLM_PORT = Number(process.env.E2E_LLM_PORT ?? 8099);
process.env.E2E_WEB_PORT = String(WEB_PORT);
process.env.E2E_API_BASE_PORT = String(API_PORT);
process.env.E2E_LLM_PORT = String(LLM_PORT);
const WEB = `http://localhost:${WEB_PORT}`;
const API = `http://localhost:${API_PORT}`;
const reuse = process.env.E2E_REUSE === "1";
const frontendCommand =
  process.env.E2E_FRONTEND_MODE === "start" || process.env.CI
    ? `npx next start -p ${WEB_PORT}`
    : `npx next dev -p ${WEB_PORT}`;

export default defineConfig({
  testDir: ".",
  testMatch: /.*\.spec\.ts/,
  outputDir: "../test-results",
  timeout: 15 * 60_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: process.env.CI
    ? [["list"], ["html", { outputFolder: "../playwright-report", open: "never" }]]
    : [["list"]],
  use: {
    baseURL: WEB,
    locale: "tr-TR",
    timezoneId: "Europe/Istanbul",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    video: process.env.E2E_BROWSER_CHANNEL ? "off" : "retain-on-failure", // the video encoder is not installed with an installed browser
    actionTimeout: 20_000,
    navigationTimeout: 60_000,
  },
  // E2E_BROWSER_CHANNEL=msedge runs the journey in an installed browser where the bundled Chromium cannot start.
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], ...(process.env.E2E_BROWSER_CHANNEL ? { channel: process.env.E2E_BROWSER_CHANNEL } : {}) } }],
  webServer: [
    {
      command: "python e2e/support/llm_stub.py",
      cwd: "..",
      url: `http://127.0.0.1:${LLM_PORT}`,
      reuseExistingServer: reuse,
      timeout: 120_000,
    },
    {
      command: "python e2e/support/start_backend.py",
      cwd: "..",
      url: `${API}/api/v1/system/health`,
      reuseExistingServer: reuse,
      timeout: 120_000,
      stdout: "pipe",
      stderr: "pipe",
    },
    {
      // The same API with a model behind it, on its own port, for the one step that needs one.
      command: "python e2e/support/start_backend.py",
      cwd: "..",
      url: `http://localhost:${MODEL_API_PORT}/api/v1/system/health`,
      reuseExistingServer: reuse,
      timeout: 300_000,
      env: { E2E_WITH_MODEL: "1", E2E_API_PORT: String(MODEL_API_PORT) },
    },
    {
      command: frontendCommand,
      cwd: "..",
      url: `${WEB}/auth/login`,
      reuseExistingServer: reuse,
      timeout: 240_000,
      env: {
        NEXTAUTH_URL: WEB,
        NEXTAUTH_SECRET: process.env.NEXTAUTH_SECRET ?? "e2e-nextauth-throwaway-secret-0123456789abcdef",
        NEXT_PUBLIC_API_URL: API,
        NEXT_TELEMETRY_DISABLED: "1",
      },
    },
  ],
});
