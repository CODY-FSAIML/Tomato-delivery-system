import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "tests",
  testMatch: "*.spec.ts",
  timeout: 100000,
  workers: 1,
  use: {
    channel: "chrome",
    baseURL: "http://127.0.0.1:4180",
    reducedMotion: "reduce",
    actionTimeout: 8000,
  },
});
