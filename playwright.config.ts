import { defineConfig, devices } from '@playwright/test';
const external = process.env.GALLERY_URL;
export default defineConfig({
  testDir: './tests', testMatch: '*.spec.ts', timeout: 60000,
  expect: { timeout: 20000 }, fullyParallel: true, workers: 2,
  retries: process.env.CI ? 1 : 0,
  reporter: [['list'], ['html', { open: 'never' }], ['json', { outputFile: 'test-results/browser.json' }]],
  use: { baseURL: external || 'http://127.0.0.1:4173/chunmomo-gallery/', trace: 'retain-on-failure', screenshot: 'only-on-failure' },
  projects: [
    { name: 'chromium', use: { ...devices['Desktop Chrome'] } },
    { name: 'firefox', use: { ...devices['Desktop Firefox'] } },
    { name: 'webkit', use: { ...devices['Desktop Safari'] } },
    { name: 'mobile', use: { ...devices['iPhone 13'], defaultBrowserType: 'chromium' } },
  ],
  webServer: external ? undefined : { command: 'npm run preview -- --port 4173 --strictPort', url: 'http://127.0.0.1:4173/chunmomo-gallery/', reuseExistingServer: !process.env.CI },
});
