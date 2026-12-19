import { mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { defineConfig, devices } from "@playwright/test";

// The scratch database lives in e2e-scratch/. Playwright clears test-results/ on every run, so it cannot be used.
mkdirSync("e2e-scratch", { recursive: true });
const scratchDb = resolve("e2e-scratch", "e2e.db").replace(/\\/g, "/");

// The end-to-end run starts its own backend on a scratch SQLite file, with a fixed key, and a dashboard
// with dummy Supabase values. Nothing here reads .env, and nothing reaches Supabase, a model or AWS.
const e2eKey = "e2e-agent-key-0123456789abcdefghijklmnopqrstuvwxyz";

export default defineConfig({
  testDir: "e2e",
  fullyParallel: false,
  workers: 1,
  reporter: [["list"]],
  use: { baseURL: "http://127.0.0.1:5173", trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: "uv run uvicorn backend.main:app --port 8000",
      url: "http://127.0.0.1:8000/api/health",
      reuseExistingServer: false,
      env: {
        DATABASE_URL: `sqlite:///${scratchDb}`,
        UNDERCOVER_API_KEY: e2eKey,
      },
    },
    {
      command: "npx vite dashboard --host 127.0.0.1 --port 5173 --strictPort",
      url: "http://127.0.0.1:5173",
      reuseExistingServer: false,
      env: {
        UC_E2E: "1",
        VITE_SUPABASE_URL: "http://127.0.0.1:9",
        VITE_SUPABASE_PUBLISHABLE_KEY: "e2e-publishable-key",
      },
    },
  ],
});
