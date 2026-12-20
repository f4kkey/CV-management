import { defineConfig } from '@playwright/test';

const externalBaseUrl = process.env.PLAYWRIGHT_BASE_URL;

export default defineConfig({
  testDir: './tests/e2e',
  use: { baseURL: externalBaseUrl || 'http://127.0.0.1:5174', channel: 'msedge', headless: true },
  webServer: externalBaseUrl ? undefined : {
    command: 'npm run dev -- --port 5174',
    url: 'http://127.0.0.1:5174',
    reuseExistingServer: false,
  },
});
