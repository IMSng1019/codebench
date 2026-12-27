import { test, expect, btn, signIn, enterCode, waitRun, shot } from './fixture'

const cpp = String.raw`#include <iostream>
int main() {
    long long x;
    std::cin >> x;
    std::cout << x * 2 << '\n';
}
`
const py = String.raw`print(int(input()) * 2)
`
test('从仅 GNU++17 开始，选装语言、运行并切回原稿', async ({ page, site }) => {
  test.skip(
    process.env.CB_E2E_RUNNER !== '1' || process.env.CB_INSTALL_TEST !== '1',
    '只在专为验收创建的空闲节点启用',
  )
  test.setTimeout(720000)
  page.setDefaultTimeout(25000)
  await signIn(page, site)
  await page.goto(site.base + '#/admin/languages')
  const admin = page.locator('.r-manager')
  const extra = admin.locator('article').filter({ hasText: /GNU\+\+20|Python 3/ })
  await expect(extra).toHaveCount(2)
  // Only an explicitly designated, dedicated test registry may be resumed.
  if (process.env.CB_RESUME_INSTALL !== '1') {
    await expect(extra.getByText('尚未安装')).toHaveCount(2)
    await extra.nth(0).getByRole('checkbox').check()
    await extra.nth(1).getByRole('checkbox').check()
    await btn(admin, '安装所选 2 项').click()
  }
  await expect(admin.getByText('已启用', { exact: true })).toHaveCount(3, { timeout: 600000 })
  await shot(page, 'languages', true)
  await expect
    .poll(
      async () =>
        ((await (await page.request.get(site.base + 'api/runs/status')).json()).languages || []).length,
      { timeout: 20000 },
    )
    .toBe(3)
  try {
    await page.goto(site.base + '#/work')
    await btn(page, '新建草稿').click()
    await enterCode(page, cpp)
    const language = page.getByLabel('工作区语言')
    const runButton = page.locator('.program-bar .primary')
    // Hold the language response while the student keeps typing into GNU++17.
    let resume!: () => void
    const resumed = new Promise<void>((ok) => {
      resume = ok
    })
    let reached!: () => void
    const intercepted = new Promise<void>((ok) => {
      reached = ok
    })
    await page.route(
      '**/api/workspaces/open',
      async (route) => {
        const response = await route.fetch()
        reached()
        await resumed
        await route.fulfill({ response })
      },
      { times: 1 },
    )
    await language.selectOption('cpp20')
    await intercepted
    const input = page.locator('.monaco-editor').first().getByRole('textbox')
    await input.focus()
    await page.keyboard.press('Control+End')
    await page.keyboard.insertText('// kept during switch')
    resume()
    await expect(language).toHaveValue('cpp20')
    for (const id of ['cpp20', 'python3', 'cpp17']) {
      await language.selectOption(id)
      await expect(language).toHaveValue(id)
      if (id !== 'cpp17')
        await enterCode(page, id === 'cpp20' ? cpp.replace('long long x;', 'long long x = 0;') : py)
      else {
        await expect(page.locator('.view-lines')).toContainText('std::cin')
        await expect(page.locator('.view-lines')).toContainText('kept during switch')
      }
      const panel = page.locator('.cb-runs')
      await btn(panel, '自定义').click()
      await btn(panel, '新建').click()
      const inputs = panel.locator('textarea')
      await inputs.first().fill('21')
      await panel.getByRole('checkbox', { name: /预期/ }).check()
      await inputs.last().fill('42')
      expect((await waitRun(page, runButton)).verdict).toBe('PASS')
    }
  } finally {
    await page.goto(site.base + '#/admin/languages')
    page.on('dialog', (d) => d.accept())
    for (const id of [1, 0]) {
      await btn(extra.nth(id), '卸载').click()
      await expect(extra.nth(id)).toContainText('尚未安装', { timeout: 30000 })
    }
    await expect(admin.getByText('已启用', { exact: true })).toHaveCount(1)
  }
})
