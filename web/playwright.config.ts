import { defineConfig, devices } from "@playwright/test"

/**
 * End-to-end tests drive the real app in Chromium against a running backend: core and the gateway
 * (with Postgres, Redis, Consul and Mailpit from compose). Playwright starts the web app itself,
 * or reuses one already running on port 3000.
 */
const ci = Boolean(process.env.CI)

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: true,
  forbidOnly: ci,
  retries: ci ? 1 : 0,
  workers: ci ? 2 : undefined,
  reporter: ci ? [["github"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: "http://localhost:3000",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: {
    command: ci ? "pnpm start" : "pnpm dev",
    url: "http://localhost:3000/sign-in",
    reuseExistingServer: !ci,
    timeout: 120_000,
  },
})
