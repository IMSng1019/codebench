import { btn, expect, signIn, test, enterCode, shot } from './fixture'

test.use({ withoutRunner: true })

test('今天从题号直接开始，临时换一项可回到刚才的计划', async ({ page, site }) => {
  await signIn(page, site)
  await btn(page, '为什么推荐这项').click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toContainText('45 分钟')
  await expect(dialog).toContainText('图书馆的借还记录')
  await btn(dialog, '关闭').click()
  await btn(page, '换一项').click()
  await expect(page.locator('.focus-copy h2')).not.toHaveText('前缀和')
  await btn(page, '上一项').click()
  await expect(page.locator('.focus-copy h2')).toHaveText('前缀和')
  await page.getByRole('button', { name: /从题号开始/ }).click()
  await dialog.getByPlaceholder(/P8218/).fill('CF 474B')
  await btn(dialog, '核对题目').click()
  await expect(dialog.locator('a')).toHaveAttribute(
    'href',
    'https://codeforces.com/problemset/problem/474/B',
  )
  await btn(dialog, '确认打开').click()
  await expect(page.locator('.statement')).toContainText('474/B')
})

test('没有运行节点时，仍可保存代码、转到推演题、再从草稿回来', async ({ page, site }) => {
  const submissions: string[] = []
  page.on('request', (req) => {
    if (req.url().includes('/api/runs/start')) submissions.push(req.url())
  })
  await signIn(page, site)
  await page.goto(site.base + '#/work/library')
  await expect(page.locator('.r-alert')).toContainText('未配置隔离节点')
  await expect(btn(page, '运行样例')).toBeDisabled()
  await enterCode(page, '// 保留这行手记\n')
  await btn(page, '先做推演题').click()
  await expect(page.getByLabel('题目类型')).toHaveValue('quiz')
  await expect(page.locator('.bank-table tbody tr')).toHaveCount(46)
  await btn(page, '今天').click()
  await page.locator('.draft-section .draft-item').first().click()
  await expect(page.locator('.view-lines')).toContainText('保留这行手记')
  expect(submissions).toEqual([])
  await page.goto(site.base + '#/map/prefix')
  await btn(page, '独立检测').click()
  await expect(page.locator('.restricted')).toContainText('独立检测')
  await expect(page.locator('.r-alert')).toContainText('未配置隔离节点')
  await expect(btn(page, '先做推演题')).toHaveCount(0)
})

test('首页可以只做推演，最近列表不把推演题当成 C++ 程序', async ({ page, site }) => {
  await signIn(page, site)
  await page.getByRole('button', { name: /推演热身/ }).click()
  await expect(page.getByLabel('题目类型')).toHaveValue('quiz')
  await btn(page.locator('.bank-table tbody tr').first(), '练习').click()
  await expect(page.locator('.workspace.paper')).toBeVisible()
  await btn(page, '今天').click()
  await expect(page.locator('.draft-item').first()).toContainText('推演题')
  await expect(page.locator('.draft-item').first()).not.toContainText('GNU++')
})

test('从示例回首页可以区分副本和原稿，继续上次打开自己的版本', async ({ page, site }) => {
  await signIn(page, site)
  await page.goto(site.base + '#/work/library')
  await enterCode(page, '// 我自己的写法\n')
  await page.goto(site.base + '#/work/library/example')
  await expect(page.locator('.view-lines')).toContainText('long long')
  await btn(page, '今天').click()
  await expect(page.locator('.draft-item').first()).toContainText('示例副本')
  await page.locator('.shortcut-card button').filter({ hasText: '继续上次' }).click()
  await expect(page.locator('.view-lines')).toContainText('我自己的写法')
  await shot(page, 'study-return')
})
