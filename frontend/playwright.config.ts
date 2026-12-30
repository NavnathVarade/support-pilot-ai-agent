import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: 'e2e',
  timeout: 60_000,
  workers: 1,
  // Set PW_CHROMIUM to use a locally installed Chromium instead of the one matching this Playwright version.
  use: { launchOptions: { executablePath: process.env.PW_CHROMIUM || undefined }, baseURL: process.env.E2E_BASE_URL ?? 'http://localhost:5173', trace: 'retain-on-failure' },
})
