import type { Page } from '@playwright/test'
import { btn, enterCode, expect, shot, signIn, test, type Site } from './fixture'

test.use({ withoutRunner: true })

const luogu = 'https://www.luogu.com.cn/problem/'
const paper = (page: Page) => page.locator('.reading iframe')
const link = (page: Page) => page.locator('.reading').getByRole('link', { name: '在原站看题' })

// Offline acceptance only. Never send a browser test or its data to an actual OJ.
async function intercept(page: Page, site: Site, deny = false) {
  const requests: { url: string; method: string; body: string | null; referer?: string }[] = []
  await page.context().route('**/*', async (route) => {
    const req = route.request()
    if (!req.url().startsWith('http') || req.url().startsWith(site.base)) return route.continue()
    requests.push({
      url: req.url(),
      method: req.method(),
      body: req.postData(),
      referer: req.headers().referer,
    })
    return route.fulfill({
      contentType: 'text/html; charset=utf-8',
      headers: deny ? { 'X-Frame-Options': 'SAMEORIGIN' } : {},
      body: '<h1>跨站阅读测试页</h1>',
    })
  })
  return requests
}

async function fromBank(page: Page, raw: string) {
  const input = page.getByLabel('OJ 题号或链接')
  await input.fill(raw)
  await btn(page, '进入工作台').click()
}

test('题库先看原站选题，列表外题号可从搜索直达，已打开的原题去重', async ({ page, site }) => {
  const requests = await intercept(page, site)
  await signIn(page, site)
  await btn(page, '题库').click()
  const table = page.locator('.bank-table')
  const row = (name: string) => table.locator('tbody tr').filter({ hasText: name })
  await expect(page.getByRole('button', { name: /原站选题/ })).toHaveAttribute('aria-pressed', 'true')
  await expect(row('求区间和').getByRole('link')).toHaveAttribute('href', luogu + 'P8218')
  await btn(row('求区间和'), '练习').click()
  await expect(btn(page, '显示原题')).toBeVisible()
  await btn(page, '题库').click()
  await expect(row('P8218')).toHaveCount(1)
  await page.getByRole('searchbox').fill('P1001')
  await btn(page, '用此题号或链接练习').click()
  await expect(page.locator('.statement h1')).toHaveText('P1001')
  await btn(page, '题库').click()
  await expect(row('P1001')).toHaveCount(1)
  await btn(page, '清除筛选').click()
  await expect(table.locator('tbody tr').first()).toContainText('P1001')
  await expect(row('P8218')).toHaveCount(1)
  await page.setViewportSize({ width: 320, height: 720 })
  await expect(btn(page, '进入工作台')).toBeInViewport({ ratio: 1 })
  await expect(row('P1001').getByRole('link')).toBeInViewport({ ratio: 1 })
  await shot(page, 'original-bank-mobile')
  await page.goto(site.base + '#/bank/prefix')
  await expect(page.getByRole('button', { name: /站内练习/ })).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByLabel('专题筛选')).toHaveValue('prefix')
  expect(requests).toEqual([])
})

test('未收录的洛谷题可直接开稿，用户点显示后才导航，换题和刷新不自动重开', async ({ page, site }) => {
  const requests = await intercept(page, site)
  await signIn(page, site)
  await btn(page, '题库').click()
  await expect(page.getByLabel('OJ 题号或链接')).toBeVisible()
  await shot(page, 'original-bank')
  const create = page.waitForRequest((r) => r.url().endsWith('/api/problems/create'))
  await fromBank(page, luogu + 'P1001?discard=yes#here')
  expect((await create).postDataJSON().rawId).toBe(luogu + 'P1001')
  await expect(page.locator('.statement')).toContainText('P1001')
  await enterCode(page, '// stored in this workspace only\n')
  await expect(paper(page)).toHaveCount(0)
  await expect(link(page)).toHaveAttribute('href', luogu + 'P1001')
  await shot(page, 'original-ready')
  expect(requests).toEqual([])
  await btn(page, '显示原题').click()
  const frame = paper(page)
  await expect(frame).toHaveAttribute('src', luogu + 'P1001')
  await expect(frame).toHaveAttribute('title', /洛谷.*P1001/)
  await expect(frame).toHaveAttribute('referrerpolicy', 'no-referrer')
  await expect(frame).toHaveAttribute('credentialless', '')
  await expect(frame).toHaveAttribute('sandbox', 'allow-scripts allow-same-origin')
  await expect(frame).toHaveAttribute('allow', /clipboard-read 'none'/)
  const testHeading = frame.contentFrame().getByRole('heading')
  await expect(testHeading).toHaveText('跨站阅读测试页')
  expect(await testHeading.evaluate(() => 'credentialless' in window && window.credentialless)).toBe(true)
  expect(requests).toEqual([{ url: luogu + 'P1001', method: 'GET', referer: undefined, body: null }])
  await btn(page, '笔记').click()
  await expect(frame).toBeHidden()
  await btn(page.locator('.read-tabs'), '题面').click()
  await expect(frame).toBeVisible()
  await expect(page.locator('.view-lines')).toContainText('stored in this workspace only')
  await btn(page, '收起原题').click()
  await expect(frame).toHaveCount(0)
  await btn(page, '显示原题').click()
  await expect(frame.contentFrame().getByRole('heading')).toBeVisible()
  await page.goto(site.base + '#/work/P8218')
  await expect(page.locator('.statement h1')).toContainText('求区间和')
  await expect(frame).toHaveCount(0)
  await page.goto(site.base + '#/work/P1001')
  await expect(page.locator('.view-lines')).toContainText('stored in this workspace only')
  await page.reload()
  await expect(btn(page, '显示原题')).toBeVisible()
  await expect(frame).toHaveCount(0)
  expect(requests).toHaveLength(2)
})

test('拒绝嵌入时原站直达始终可用，导入的私有版本仍能恢复', async ({ page, site }) => {
  const requests = await intercept(page, site, true)
  await signIn(page, site)
  await page.goto(site.base + '#/work/P8218')
  await btn(page, '粘贴题面或导入文件').click()
  await page.locator('dialog textarea').fill('# 我的练习\n## 描述\n只在本站保存的内容')
  await btn(page, '识别分区与样例').click()
  await btn(page, '预览编辑结果').click()
  await btn(page, '确认保存为私有版本').click()
  await expect(page.locator('.statement')).toContainText('只在本站保存的内容')
  await btn(page, '显示原题').click()
  await expect.poll(() => requests.length).toBe(1)
  await expect(link(page)).toBeVisible()
  await expect(link(page)).toHaveAttribute('rel', 'noopener noreferrer')
  await expect(link(page)).toHaveAttribute('target', '_blank')
  const popup = page.context().waitForEvent('page')
  await link(page).click()
  const other = await popup
  await expect(other.getByRole('heading')).toBeVisible()
  expect(await other.evaluate(() => window.opener === null)).toBe(true)
  await other.close()
  expect(requests[1]).toEqual({ url: luogu + 'P8218', method: 'GET', referer: undefined, body: null })
  await btn(page, '收起原题').click()
  await expect(page.locator('.statement .markdown')).toContainText('只在本站保存的内容')
  await page.reload()
  await expect(page.locator('.statement .markdown')).toContainText('只在本站保存的内容')
  await expect(paper(page)).toHaveCount(0)
  expect(requests).toHaveLength(2)
})

test('宽屏、笔记本和手机能切换原题与代码，保留阅读区和编辑器', async ({ page, site }) => {
  const requests = await intercept(page, site)
  await signIn(page, site)
  await page.goto(site.base + '#/work/P8218')
  await btn(page, '显示原题').click()
  await expect(paper(page).contentFrame().getByRole('heading')).toBeVisible()
  for (const [width, height] of [
    [1366, 768],
    [1920, 1080],
    [390, 844],
    [320, 640],
  ]) {
    await page.setViewportSize({ width, height })
    if (width === 1920) await btn(page, '切换深色').click()
    await expect(paper(page)).toBeInViewport({ ratio: 0.98 })
    await expect(link(page)).toBeInViewport({ ratio: 1 })
    await expect(btn(page, '收起原题')).toBeInViewport({ ratio: 1 })
    await expect(page.locator('.project-actions a')).toBeInViewport({ ratio: 1 })
    const area = (await paper(page).boundingBox())!
    expect(area.height).toBeGreaterThan(height * 0.5)
    expect(area.width).toBeGreaterThan(width * (width < 830 ? 0.9 : 0.38))
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(width)
    if (width < 830) await btn(page.locator('.mobile-tools'), '代码').click()
    await expect(page.locator('.monaco-editor').first()).toBeVisible()
    if (width < 830) await btn(page.locator('.mobile-tools'), '题面').click()
  }
  await btn(page, '收起原题').click()
  await expect(btn(page, '显示原题')).toBeInViewport({ ratio: 1 })
  await shot(page, 'original-mobile')
  expect(requests).toHaveLength(1)
})

test('CF 与校站只直达规范原题，错误链接不建稿', async ({ page, site }) => {
  const requests = await intercept(page, site)
  await signIn(page, site)
  await btn(page, '题库').click()
  await fromBank(page, 'https://www.luogu.com.cn/problem/CF474B')
  await expect(page.getByRole('status')).toContainText('未识别')
  expect((await (await page.request.get(site.base + 'api/problems')).json()).private).toHaveLength(0)
  for (const [raw, url] of [
    [
      'https://codeforces.com/contest/123/problem/A2?x=1',
      'https://codeforces.com/problemset/problem/123/A2',
    ],
    ['oj7.cn/d/team-2/p/X.4#here', 'https://www.oj7.cn/d/team-2/p/X.4'],
  ]) {
    await fromBank(page, raw)
    await expect(link(page)).toHaveAttribute('href', url)
    await expect(btn(page, '显示原题')).toHaveCount(0)
    await expect(paper(page)).toHaveCount(0)
    await btn(page, '题库').click()
  }
  expect(requests).toEqual([])
})

test('弹窗预览不发送链接参数或登录信息，清除后可直接用回同一题', async ({ page, site }) => {
  const requests = await intercept(page, site)
  const bodies: string[] = []
  page.on('request', (req) => {
    if (req.url().startsWith(site.base + 'api/problems/') && req.method() === 'POST')
      bodies.push(req.postDataJSON().rawId)
  })
  await signIn(page, site)
  await page.getByRole('button', { name: /从题号开始/ }).click()
  const dialog = page.getByRole('dialog')
  const input = dialog.getByPlaceholder(/P8218/)
  await input.fill('https://user:password@oj7.cn/p/X')
  await btn(dialog, '核对题目').click()
  await expect(dialog).toContainText('不含账号信息')
  expect(bodies).toEqual([])
  await input.fill(luogu + 'P8218?discard#fragment')
  await btn(dialog, '核对题目').click()
  await expect(dialog.getByRole('link')).toHaveAttribute('href', luogu + 'P8218')
  await btn(dialog, '确认打开').click()
  await expect(btn(page, '显示原题')).toBeVisible()
  expect(bodies).toEqual([luogu + 'P8218', luogu + 'P8218'])
  expect(requests).toEqual([])
})

test('浏览器缺少无凭据框架时，原站直接阅读仍可用', async ({ page, site }) => {
  await page.addInitScript(() => {
    Reflect.deleteProperty(HTMLIFrameElement.prototype, 'credentialless')
  })
  const requests = await intercept(page, site)
  await signIn(page, site)
  await page.goto(site.base + '#/work/P8218')
  await expect(link(page)).toHaveAttribute('href', luogu + 'P8218')
  await expect(btn(page, '显示原题')).toHaveCount(0)
  await expect(paper(page)).toHaveCount(0)
  expect(requests).toEqual([])
})

test('重新输入后，迟到的核对结果不会换掉当前题号或原站链接', async ({ page, site }) => {
  const requests = await intercept(page, site)
  await signIn(page, site)
  await page.getByRole('button', { name: /从题号开始/ }).click()
  const dialog = page.getByRole('dialog')
  const input = dialog.getByPlaceholder(/P8218/)
  let release!: () => void
  const gate = new Promise<void>((resolve) => {
    release = resolve
  })
  await page.route('**/api/problems/preview', async (route) => {
    if (route.request().postDataJSON().rawId !== 'P8218') return route.continue()
    const response = await route.fetch()
    await gate
    await route.fulfill({ response })
  })
  const late = page.waitForResponse(
    (r) => r.url().endsWith('/api/problems/preview') && r.request().postDataJSON().rawId === 'P8218',
  )
  const first = page.waitForRequest((r) => r.url().endsWith('/api/problems/preview'))
  await input.fill('P8218')
  await btn(dialog, '核对题目').click()
  await first
  const cf = 'https://codeforces.com/problemset/problem/474/B'
  try {
    await input.fill('CF 474B')
    await btn(dialog, '核对题目').click()
    await expect(dialog.getByRole('link')).toHaveAttribute('href', cf)
  } finally {
    release()
  }
  await (await late).finished()
  await expect(input).toHaveValue('CF 474B')
  await expect(dialog.getByRole('link')).toHaveAttribute('href', cf)
  await btn(dialog, '确认打开').click()
  await expect(link(page)).toHaveAttribute('href', cf)
  expect(requests).toEqual([])
})

for (const external of [false, true]) {
  test(
    '比赛按本场规则' + (external ? '仅允许原站新标签页' : '禁用所有原题入口'),
    async ({ page, site }) => {
      const requests = await intercept(page, site)
      await signIn(page, site)
      await btn(page, '限时模拟').click()
      if (external) {
        await btn(page, '自定规则模拟').click()
        await page.getByLabel('原题链接').check()
      }
      await page.locator('.problem-picker button').filter({ hasText: 'P8218' }).click()
      await btn(page, '开始计时').click()
      await btn(page, '进入所选题目').click()
      await expect(btn(page, '比赛面板')).toBeVisible()
      await expect(btn(page, '显示原题')).toHaveCount(0)
      await expect(paper(page)).toHaveCount(0)
      if (external) await expect(link(page)).toHaveAttribute('href', luogu + 'P8218')
      else await expect(page.locator('a[href*="luogu.com.cn"]')).toHaveCount(0)
      expect(requests).toEqual([])
    },
  )
}
