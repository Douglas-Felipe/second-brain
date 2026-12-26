import { defineConfig, devices } from "@playwright/test";

const port = 8010;

export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  workers: 4,
  timeout: 20_000,
  use: { baseURL: `http://localhost:${port}`, trace: "retain-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: `uv run python tests/e2e_server.py ${port}`,
    cwd: "../backend",
    url: `http://localhost:${port}/healthz`,
    timeout: 60_000,
  },
});
