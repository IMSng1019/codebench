import { test as baseTest, expect, type Page, type Locator } from '@playwright/test'
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { createInterface } from 'node:readline'
import path from 'node:path'

export type Site = { base: string; secret: string; advanceStudyDay: () => Promise<void> }
export const test = baseTest.extend<{ site: Site; withoutRunner: boolean }>({
  withoutRunner: [false, { option: true }],
  site: async ({ withoutRunner }, use) => {
    const cwd = path.resolve(process.cwd(), '..')
    const exe =
      process.env.CB_TEST_PYTHON ||
      path.join(cwd, '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python')
    const proc = spawn(exe, ['-m', 'core.tests.browser_server'], {
      cwd,
      env: { ...process.env, ...(withoutRunner ? { CB_E2E_RUNNER: '0' } : {}), PYTHONUTF8: '1' },
      windowsHide: true,
      stdio: ['pipe', 'pipe', 'inherit'],
    })
    const reader = createInterface({ input: proc.stdout })
    const exit = once(proc, 'exit')
    try {
      const line = await Promise.race([
        once(reader, 'line'),
        exit.then(() => {
          throw new Error('未成功启动临时 Django 服务')
        }),
      ])
      const site = JSON.parse(String(line[0]))
      if (!/^http:\/\/127\.0\.0\.1:\d+\/$/.test(site.base)) throw new Error('验收只允许回环测试库')
      const advanceStudyDay = async () => {
        const reply = once(reader, 'line')
        proc.stdin.write('next-study-day\n')
        expect((await reply)[0]).toBe('advanced')
      }
      await use({ ...site, advanceStudyDay })
    } finally {
      if (proc.exitCode == null) proc.stdin.end('\n')
      const [code] = await exit
      reader.close()
      expect(code, '临时站点未能正常退出并清理测试库').toBe(0)
    }
  },
})
export { expect }
export const btn = (page: Page | Locator, name: string) => page.getByRole('button', { name, exact: true })
export async function signIn(page: Page, site: Site, name = 'lin', secret = site.secret) {
  await page.goto(site.base)
  await page.fill('#username', name)
  await page.fill('#password', secret)
  await btn(page, '登录').click()
  await expect(page.locator('.today-grid')).toBeVisible()
}
export async function shot(page: Page, name: string, fullPage = false) {
  const capture = process.env.CB_CAPTURE
  if (capture !== '1' && capture !== 'review') return
  const folder = capture === 'review' ? '../.cache/learning-walkthrough/final/' : '../docs/screenshots/'
  const transient = page.locator('.flash button')
  if (await transient.isVisible()) {
    if (await page.locator('dialog[open]').count()) await expect(transient).toBeHidden()
    else await transient.click({ timeout: 1500 }).catch(() => {})
  }
  await page.evaluate(() => document.fonts.ready)
  await page.screenshot({ path: folder + name + '.png', fullPage, animations: 'disabled' })
}
export async function enterCode(page: Page, body: string) {
  const editor = page.locator('.monaco-editor').first()
  await expect(editor).toBeVisible()
  const input = editor.getByRole('textbox', { name: '代码编辑器' })
  await input.focus()
  await expect(input).toBeFocused()
  await page
    .context()
    .grantPermissions(['clipboard-read', 'clipboard-write'], { origin: new URL(page.url()).origin })
  await page.evaluate((code) => navigator.clipboard.writeText(code), body)
  await page.keyboard.press('Control+a')
  const saved = page.waitForResponse(
    (r) =>
      r.url().endsWith('/api/workspaces/save') &&
      r.request().method() === 'POST' &&
      Object.values(r.request().postDataJSON().files).some(
        (text) => String(text).replaceAll('\r\n', '\n') === body,
      ),
    { timeout: 10000 },
  )
  await page.keyboard.press('Control+v')
  await page.keyboard.press('Control+Home')
  await page.keyboard.press('Control+s')
  const result = await (await saved).json()
  expect(result.error).toBeUndefined()
  const snap = await page.request.get(new URL('/api/snapshots/' + result.id, page.url()).href)
  expect(Object.values((await snap.json()).files)).toContain(body)
  await expect(page.locator('.sync-state')).toContainText('已同步')
}
export async function waitRun(page: Page, trigger: Locator) {
  await expect(trigger).toBeEnabled()
  const opened = page.waitForResponse(
    (r) => r.url().endsWith('/api/runs/start') && r.request().method() === 'POST',
  )
  await trigger.click()
  const queued = await (await opened).json()
  expect(queued.error, queued.error).toBeUndefined()
  const outcome = await page.waitForResponse(
    async (response) => {
      if (!response.url().includes('/runs/' + queued.id + '?')) return false
      const data = await response.json()
      return ['finished', 'error', 'cancelled'].includes(data.state)
    },
    { timeout: 120000 },
  )
  const result = await outcome.json()
  await expect(page.locator('.r-task')).toHaveCount(0)
  return result
}
