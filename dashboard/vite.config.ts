import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The repo's .env holds the VITE_ variables, so the dev server reads it from the repo root.
export default defineConfig({
  root: fileURLToPath(new URL(".", import.meta.url)),
  // The build and the dev server read .env from the repo root. The tests never do, so they keep their own values.
  envDir:
    process.env.VITEST || process.env.UC_E2E ? undefined : fileURLToPath(new URL("..", import.meta.url)),
  plugins: [react()],
  server: {
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
  test: {
    environment: "jsdom",
    setupFiles: [fileURLToPath(new URL("./src/setupTests.ts", import.meta.url))],
    globals: false,
  },
});
