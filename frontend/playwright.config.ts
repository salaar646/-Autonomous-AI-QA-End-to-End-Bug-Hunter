import { defineConfig } from "@playwright/test";
export default defineConfig({
  testDir: "generated",
  use: { launchOptions: { executablePath: process.env.CHROMIUM_PATH } },
});
