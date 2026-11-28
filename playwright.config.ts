import { defineConfig, devices } from '@playwright/test';
const external = process.env.GALLERY_URL;
const production = !!external || process.env.GALLERY_PRODUCTION === '1';
const scope = production ? 'production' : 'integration';
const port = production ? 4174 : 4173;
export default defineConfig({
  testDir: './tests', testMatch: production ? 'production.spec.ts' : 'gallery.spec.ts', timeout: 60000,
  expect: { timeout: 20000 }, fullyParallel: true, workers: 2,
  retries: process.env.CI ? 1 : 0,
  outputDir: `test-results/${scope}/runs`,
  reporter: [['list'], ['html', { open: 'never', outputFolder: `playwright-report/${scope}` }], ['json', { outputFile: `test-results/${scope}/browser.json` }]],
  use: { baseURL: external || `http://127.0.0.1:${port}/chunmomo-gallery/`, trace: 'retain-on-failure', screenshot: 'only-on-failure' },
  projects: [
    { name: 'chromium', use: { ...devices['Desktop Chrome'] } },
    { name: 'firefox', use: { ...devices['Desktop Firefox'] } },
    { name: 'webkit', use: { ...devices['Desktop Safari'] } },
    { name: 'mobile', use: { ...devices['iPhone 13'], defaultBrowserType: 'chromium' } },
  ],
  webServer: external ? undefined : { command: production ? `npm run preview -- --port ${port} --strictPort` : `npm run preview -- --outDir dist-test --port ${port} --strictPort`, url: `http://127.0.0.1:${port}/chunmomo-gallery/`, reuseExistingServer: false },
});
