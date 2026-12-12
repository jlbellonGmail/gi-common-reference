// [SIMULADO] browser tests: the built screen, with the Reference and branding responses simulated in the browser
// (page.route). They prove the screen's behavior and accessibility, not the catalog: see playwright.real.config.ts.
import { defineConfig, devices } from '@playwright/test';

const port = 4181;
export default defineConfig({
  testDir: 'e2e',
  testMatch: /countries\.spec\.ts$/,
  fullyParallel: true,
  expect: { timeout: 15_000 },
  forbidOnly: !!process.env.CI,
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: { baseURL: `http://127.0.0.1:${port}`, trace: 'retain-on-failure' },
  projects: [
    { name: 'chromium', use: { ...devices['Desktop Chrome'] } },
    { name: 'firefox', use: { ...devices['Desktop Firefox'] } },
    { name: 'webkit', use: { ...devices['Desktop Safari'] } },
  ],
  // Upstreams point nowhere: every request the tests do not simulate fails instead of reaching a real service.
  webServer: { command: `node scripts/serve.mjs --port ${port}`, url: `http://127.0.0.1:${port}/countries/`, reuseExistingServer: false, env: { GI_REFERENCE_URL: 'http://127.0.0.1:9', GI_BRANDING_URL: 'http://127.0.0.1:9' } },
});
