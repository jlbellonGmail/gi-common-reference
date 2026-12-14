// [REAL] acceptance (CA-1..CA-3): the screen served against the real GI-COMMON-REFERENCE API with the incorporated
// catalog release and the real GI branding service (Supabase gi-dev or the local replica). Nothing is simulated.
//   GI_REFERENCE_URL, GI_BRANDING_URL and GI_E3_USERS (test-users.json of the GI Design System) are required.
import { defineConfig, devices } from '@playwright/test';

const port = Number(process.env.GI_COUNTRIES_PORT ?? 4182);
export default defineConfig({
  testDir: 'e2e',
  testMatch: /countries\.real\.spec\.ts$/,
  workers: 1,
  timeout: 120_000,
  expect: { timeout: 30_000 },
  reporter: 'list',
  use: { baseURL: `http://127.0.0.1:${port}`, trace: 'retain-on-failure', ...devices['Desktop Chrome'] },
  webServer: { command: `node scripts/serve.mjs --port ${port}`, url: `http://127.0.0.1:${port}/countries/`, reuseExistingServer: false, timeout: 60_000 },
});
