import { defineConfig, devices } from "@playwright/test"

/**
 * Records the demo video (docs/demo.gif is made from it by `make demo-gif`). Not a test: it runs
 * against an app that is already up with the sample documents seeded, at human pace.
 */
export default defineConfig({
  testDir: ".",
  timeout: 300_000,
  reporter: "list",
  outputDir: "./recording",
  use: {
    ...devices["Desktop Chrome"],
    baseURL: process.env.DEMO_URL ?? "http://localhost:3000",
    viewport: { width: 1280, height: 760 },
    video: { mode: "on", size: { width: 1280, height: 760 } },
    launchOptions: { slowMo: 60 },
  },
})
