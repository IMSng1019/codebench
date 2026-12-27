import { defineConfig } from '@playwright/test'

export default defineConfig({
  testDir: './tests',
  timeout: 80_000,
  expect: { timeout: 10_000 },
  workers: 1,
  reporter: 'list',
  use: {
    baseURL: process.env.CB_BROWSER_URL || 'http://127.0.0.1:8173',
    channel: process.env.CB_BROWSER_CHANNEL || (process.platform === 'win32' ? 'msedge' : 'chromium'),
    viewport: { width: 1366, height: 768 },
    locale: 'zh-CN',
    timezoneId: 'Asia/Shanghai',
    screenshot: 'only-on-failure',
    trace: 'off',
  },
})
