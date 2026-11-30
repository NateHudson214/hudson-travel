import { defineConfig } from '@playwright/test'
import process from 'node:process'
const backendPort = Number(process.env.MARKET_TEST_BACKEND_PORT ?? 8878)
const frontendPort = Number(process.env.MARKET_TEST_FRONTEND_PORT ?? 5299)
for (const port of [backendPort, frontendPort]) {
  if (!Number.isInteger(port) || port < 1024 || port > 65535) throw new Error('Invalid browser-test port')
}
if (backendPort === frontendPort) throw new Error('Browser-test ports must be distinct')
const env = { MARKET_TEST_BACKEND_PORT: String(backendPort), MARKET_TEST_FRONTEND_PORT: String(frontendPort) }
export default defineConfig({
  testDir: './e2e', testMatch: '**/*.spec.js', fullyParallel: false, workers: 1,
  // A failure stays a failure: do not hide it behind an automatic retry.
  retries: 0, forbidOnly: !!process.env.CI, timeout: 60_000,
  expect: { timeout: 12_000 },
  reporter: [['list'], ['html', { open: 'never' }], ['json', { outputFile: 'test-results/results.json' }]],
  use: { baseURL: `http://127.0.0.1:${frontendPort}`, browserName: 'chromium',
    viewport: { width: 1280, height: 900 }, serviceWorkers: 'block',
    trace: 'retain-on-failure', screenshot: 'only-on-failure', video: 'off' },
  webServer: [
    { command: 'node e2e/server.mjs backend', url: `http://127.0.0.1:${backendPort}/api/browser-test/status`, env,
      reuseExistingServer: false, timeout: 30_000, gracefulShutdown: { signal: 'SIGINT', timeout: 10_000 } },
    { command: 'node e2e/server.mjs frontend', url: `http://127.0.0.1:${frontendPort}`, env,
      reuseExistingServer: false, timeout: 30_000, gracefulShutdown: { signal: 'SIGINT', timeout: 10_000 } },
  ],
})
