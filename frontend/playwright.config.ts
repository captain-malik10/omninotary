import { defineConfig, devices } from "@playwright/test";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

/**
 * E2E suite. Starts (or reuses) Django on :8000 — using backend/.env, i.e. the real PostgreSQL — and Vite on :5173.
 * global-setup reseeds the demo data before the run; global-teardown reseeds again afterwards.
 * When Playwright starts the backend itself it raises the login throttle so many sign-ins in a row are allowed.
 * If you reuse your own backend, start it with THROTTLE_LOGIN=1000/min (see README "End-to-end tests").
 */
const API_PORT = process.env.E2E_API_PORT ?? "8000";
const WEB_PORT = process.env.E2E_WEB_PORT ?? "5173";
const backendDir = path.resolve(__dirname, "../backend");
const python = process.platform === "win32"
  ? path.join(backendDir, ".venv", "Scripts", "python.exe")
  : path.join(backendDir, ".venv", "bin", "python");

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  timeout: 90_000,
  expect: { timeout: 15_000 },
  reporter: [["list"], ["html", { open: "never", outputFolder: "playwright-report" }]],
  globalSetup: "./e2e/global-setup.ts",
  globalTeardown: "./e2e/global-teardown.ts",
  use: {
    baseURL: `http://localhost:${WEB_PORT}`,
    timezoneId: "Africa/Mogadishu",
    locale: "en-US",
    viewport: { width: 1366, height: 900 },
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"], viewport: { width: 1366, height: 900 } } }],
  webServer: [
    {
      command: `"${python}" manage.py runserver 127.0.0.1:${API_PORT} --noreload`,
      cwd: backendDir,
      url: `http://127.0.0.1:${API_PORT}/admin/login/`,
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
      env: {
        THROTTLE_LOGIN: "1000/min", THROTTLE_ANON: "1000/min", ALLOW_DEMO_RESET: "True", PYTHONUNBUFFERED: "1",
        ...(process.env.ENV_FILE ? { ENV_FILE: process.env.ENV_FILE } : {}),
      },
    },
    {
      command: `npx vite --port ${WEB_PORT} --strictPort`,
      url: `http://localhost:${WEB_PORT}`,
      env: { API_TARGET: `http://127.0.0.1:${API_PORT}` },
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
    },
  ],
});
