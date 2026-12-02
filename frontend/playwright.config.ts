import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  workers: 1,
  use: {
    baseURL: process.env.LLP_STUDY_URL ?? "http://127.0.0.1:8137",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
