import { resolve } from 'node:path'
import type { Page } from '@playwright/test'
import { btn, enterCode, expect, signIn, test, type Site } from './fixture'

const a = '图书馆的借还记录',
  b = '观测站的降温次数',
  c = '首个到达刻度'
const titles = [a, b, c]
const choose = (page: Page, i: number) =>
  btn(page.locator('.race-list'), String.fromCharCode(i + 65) + ' · ' + titles[i])
const post = async (page: Page, site: Site, path: string, payload: object) => {
  const token = (await page.context().cookies(site.base)).find((cookie) => cookie.name.endsWith('cbcsrf'))
  return page.request.post(site.base + 'api/' + path, {
    data: payload,
    headers: { 'X-CSRFToken': token?.value ?? '' },
  })
}
const evidence = async (page: Page, name: string) => {
  if (process.env.CB_CONTEST_ARTIFACTS === '1')
    await page.screenshot({ path: '.cache/contest-results/' + name + '.png', animations: 'disabled' })
}

async function prepare(page: Page, site: Site) {
  const external: string[] = []
  const errors: string[] = []
  page.on('pageerror', (e) => errors.push(e.message))
  await page.context().route('**/*', async (route) => {
    const url = new URL(route.request().url())
    if (url.origin !== new URL(site.base).origin) {
      external.push(url.origin)
      return route.abort()
    }
    // With a dedicated build, serve only the static build outputs directly.
    // Every API call still uses fixture.ts's private loopback Django instance.
    if (
      process.env.CB_CONTEST_ISOLATED_BUILD === '1' &&
      (/^\/assets\/[\w.-]+$/.test(url.pathname) || url.pathname === '/' || url.pathname === '/mark.svg')
    ) {
      const file = url.pathname === '/' ? 'index.html' : url.pathname.slice(1)
      return route.fulfill({ path: resolve('.cache', 'contest-build', file) })
    }
    return route.continue()
  })
  await signIn(page, site)
  return () => {
    expect(external).toEqual([])
    expect(errors).toEqual([])
  }
}

async function setup(page: Page, count = 3) {
  await btn(page, '限时模拟').click()
  await expect(page.getByRole('heading', { name: '限时训练', exact: true })).toBeVisible()
  for (let i = 0; i < count; i++) await btn(page.locator('.problem-picker'), titles[i]).click()
}

async function start(page: Page) {
  const response = page.waitForResponse((r) => r.url().endsWith('/api/contests/start'))
  await btn(page, '开始计时').click()
  const data = await (await response).json()
  expect(data.error).toBeUndefined()
  await expect(choose(page, 0)).toHaveAttribute('aria-pressed', 'true')
  return data
}

async function end(page: Page) {
  page.once('dialog', (dialog) => dialog.accept())
  await btn(page, '结束比赛').click()
  await expect(btn(page, '赛后复盘')).toBeVisible()
  await btn(page, '赛后复盘').click()
}

test('交接表换题自动保存，顺序、机时、手记、补题与空白重练', async ({ page, site }) => {
  const clear = await prepare(page, site)
  const index = await post(page, site, 'notebook', {
    category: 'template',
    title: '赛前模板索引条目',
    language: 'cpp17',
    body: '不应进入打印页的正文',
  })
  expect(index.ok()).toBeTruthy()
  await setup(page)
  await page.getByLabel('比赛名', { exact: true }).fill('赛前机时训练')
  await page.getByLabel(/附上个人资料索引/).check()
  await page.emulateMedia({ media: 'print' })
  await expect(page.locator('.race-paper')).toContainText('赛前模板索引条目')
  await expect(page.locator('.race-paper')).not.toContainText('不应进入打印页的正文')
  await expect(page.locator('.race-paper')).toContainText('核对题号、语言标准和主程序版本')
  await page.emulateMedia({ media: 'screen' })
  const race = await start(page)
  await expect(page.locator('.race-summary')).toContainText('已停用')
  await expect(page.locator('.race-paper')).not.toContainText('赛前模板索引条目')
  await btn(page, '读题、分工与交接').click()
  await page.getByLabel('读题人', { exact: true }).fill('甲')
  await page.getByLabel('预计机时（分钟）', { exact: true }).fill('12')
  await page.getByLabel('换题理由', { exact: true }).fill('先手算一个极端输入')
  await choose(page, 1).click()
  await expect(choose(page, 1)).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByLabel('读题人', { exact: true })).toHaveValue('')
  await page.getByLabel('读题人', { exact: true }).fill('乙')
  await page.getByRole('textbox', { name: '最小失败输入', exact: true }).fill('2 1\n0 -1\n2 2')
  await page.getByLabel('核对题号、语言标准和主程序版本', { exact: true }).check()
  await btn(page, '加入队列 · B').click()
  await choose(page, 2).click()
  await btn(page, '加入队列 · C').click()
  await btn(page, '上移 C · ' + c).click()
  await expect(page.locator('.race-queue').first()).toContainText(c)
  await choose(page, 0).click()
  await expect(page.getByLabel('读题人', { exact: true })).toHaveValue('甲')
  await btn(page, '时间轴').click()
  await expect(page.locator('.race-events')).toContainText('先手算一个极端输入')
  await btn(page, '暂时离机').click()
  await btn(page, '继续计入本题').click()
  await page.getByLabel('事件类型').selectOption('verdict')
  await page.getByLabel('手记结果', { exact: true }).selectOption('WA')
  await btn(page, '添加记录').click()
  await page.locator('.race-event').getByRole('button', { name: '更正' }).click()
  await page.getByLabel('手记结果', { exact: true }).selectOption('AC')
  await btn(page, '保存更正').click()
  await expect(page.locator('.race-overview')).toContainText('1 / 3')
  await btn(page, '撤回').click()
  await expect(page.locator('.race-overview')).toContainText('0 / 3')
  await btn(page, '恢复手记').click()
  await expect(page.locator('.race-overview')).toContainText('1 / 3')
  await page.reload()
  await expect(choose(page, 0)).toHaveAttribute('aria-pressed', 'true')
  await evidence(page, 'timeline')
  await btn(page, '下一题上机').click()
  await expect(choose(page, 2)).toHaveAttribute('aria-pressed', 'true')
  await choose(page, 1).click()
  await btn(page, '读题、分工与交接').click()
  await expect(page.getByLabel('读题人', { exact: true })).toHaveValue('乙')
  await expect(page.getByRole('textbox', { name: '最小失败输入', exact: true })).toHaveValue(
    '2 1\n0 -1\n2 2',
  )
  await expect(page.getByLabel('核对题号、语言标准和主程序版本', { exact: true })).toBeChecked()
  await evidence(page, 'handoff')
  await page.emulateMedia({ media: 'print' })
  await expect(page.locator('.race-paper')).toContainText('0 -1')
  await expect(page.locator('.race-paper')).toContainText('乙')
  await page.emulateMedia({ media: 'screen' })
  await end(page)
  await page.getByLabel('最早的卡点', { exact: true }).fill('遗漏边界')
  await page.getByLabel('整场总结', { exact: true }).fill('每次先写最小输入')
  await btn(page, '加入明日补题').click()
  await expect(page.getByText('已安排隔日补题', { exact: true })).toBeVisible()
  const history = await (await page.request.get(site.base + 'api/contests/' + race.id)).json()
  expect(history.review).toBe('每次先写最小输入')
  expect(history.board.cooling.reviewCause).toBe('遗漏边界')
  expect(history.score.solved).toBe(1)
  await page.getByLabel('重练范围').selectOption('one')
  await page.getByLabel('重练时长（分钟）').fill('15')
  await btn(page, '限时重练').click()
  await expect(btn(page, 'A · ' + b)).toBeVisible()
  await expect(page.locator('.race-overview')).toContainText('0 / 1')
  await btn(page, '读题、分工与交接').click()
  await expect(page.getByLabel('读题人', { exact: true })).toHaveValue('')
  clear()
})

test('切题期间网络失败保留表单并能手动重试', async ({ page, site }) => {
  const clear = await prepare(page, site)
  await setup(page, 2)
  const race = await start(page)
  await btn(page, '读题、分工与交接').click()
  const url = site.base + 'api/contests/' + race.id
  await page.route(url, (route) =>
    route.request().method() === 'POST' ? route.abort('internetdisconnected') : route.fallback(),
  )
  await page.getByLabel('读题人', { exact: true }).fill('未提交的本地修改')
  await choose(page, 1).click()
  await expect(page.locator('.race-panel [aria-live]')).toContainText('未保存')
  await expect(choose(page, 0)).toHaveAttribute('aria-pressed', 'true')
  await expect(page.getByLabel('读题人', { exact: true })).toHaveValue('未提交的本地修改')
  await page.unroute(url)
  await btn(page.locator('.race-panel'), '重试').click()
  await expect(page.locator('.race-panel [aria-live]')).toHaveText('已同步')
  await choose(page, 1).click()
  await expect(choose(page, 1)).toHaveAttribute('aria-pressed', 'true')
  const record = await (await page.request.get(url)).json()
  expect(record.board.library.reader).toBe('未提交的本地修改')
  clear()
})

test('交接请求晚于结束确认时应进入补记，不能修改赛时原表', async ({ page, site }) => {
  const clear = await prepare(page, site)
  await setup(page, 1)
  const race = await start(page)
  await btn(page, '读题、分工与交接').click()
  await page.getByLabel('读题人', { exact: true }).fill('赛中读题人')
  await expect(page.locator('.race-panel [aria-live]')).toHaveText('已同步')
  const url = site.base + 'api/contests/' + race.id
  let release!: () => void
  const paused = new Promise<void>((resolve) => {
    release = resolve
  })
  await page.route(url, async (route) => {
    if (route.request().method() === 'POST' && route.request().postDataJSON().action === 'board')
      await paused
    return route.fallback()
  })
  const pending = page.waitForRequest(
    (r) => r.url() === url && r.method() === 'POST' && r.postDataJSON().action === 'board',
  )
  await page.getByLabel('读题人', { exact: true }).fill('延迟到达')
  await pending
  try {
    const closed = await post(page, site, 'contests/' + race.id, { action: 'end' })
    expect(closed.ok()).toBeTruthy()
  } finally {
    release()
  }
  await btn(page, '赛后复盘').click()
  await expect(page.getByLabel('赛后补记')).toHaveValue(/延迟到达/)
  await btn(page, '读题、分工与交接').click()
  await expect(page.getByLabel('读题人', { exact: true })).toHaveValue('赛中读题人')
  clear()
})

test('正式比赛阻断历史、AI 和旧稿，赛后打开本人原稿副本', async ({ page, site }) => {
  const clear = await prepare(page, site)
  await setup(page, 2)
  await btn(page, '正式比赛').click()
  await expect(page.getByLabel('允许站内自测')).not.toBeChecked()
  const race = await start(page)
  expect(race.rules.ai).toBe(false)
  expect((await page.request.get(site.base + 'api/tutor/memory')).status()).toBe(403)
  expect((await page.request.get(site.base + 'api/contests?sheet=1')).status()).toBe(403)
  expect((await post(page, site, 'tutor/preview', { mode: 'full' })).status()).toBe(403)
  await btn(page, '进入所选题目').click()
  await expect(btn(page, '比赛面板')).toBeVisible()
  await expect(btn(page, 'AI 老师')).toHaveCount(0)
  const body = '// race copy sentinel\nint main(){ return 17; }\n'
  await enterCode(page, body)
  await btn(page, '比赛面板').click()
  await end(page)
  await btn(page, '打开原稿的复盘副本').click()
  await expect(page.locator('.monaco-editor').first()).toBeVisible()
  await expect(page.locator('.monaco-editor').first()).toContainText('sentinel')
  const copyId = Number(new URL(page.url()).hash.split('w').at(-1))
  const all = await (await page.request.get(site.base + 'api/workspaces')).json()
  const original = all.items.find((item: any) => item.contest === race.id)
  const copy = all.items.find((item: any) => item.workspace === copyId)
  expect(original.workspace).not.toBe(copy.workspace)
  expect(copy.contest).toBeNull()
  await enterCode(page, body.replace('17', '11'))
  const preserved = await (await page.request.get(site.base + 'api/contests/' + race.id)).json()
  const source = await (
    await page.request.get(site.base + 'api/snapshots/' + preserved.drafts.library[0].snapshot)
  ).json()
  expect(source.files['main.cpp']).toBe(body)
  clear()
})

test('两页冲突保留本页交接内容，窄屏与深色模式不横溢', async ({ page, site }) => {
  const clear = await prepare(page, site)
  await setup(page, 2)
  await start(page)
  const other = await page.context().newPage()
  await other.goto(page.url())
  await btn(other, '读题、分工与交接').click()
  await btn(page, '读题、分工与交接').click()
  await page.getByLabel('读题人', { exact: true }).fill('甲')
  await expect(page.locator('.race-panel [aria-live]')).toHaveText('已同步')
  await other.getByLabel('读题人', { exact: true }).fill('乙')
  await expect(other.locator('.race-conflict')).toBeVisible()
  await expect(other.getByLabel('本页尚未同步的改动')).toHaveValue(/乙/)
  await expect(other.getByLabel('已同步的版本')).toHaveValue(/甲/)
  await btn(other, '保留本页改动').click()
  await expect(other.locator('.race-panel [aria-live]')).toHaveText('已同步')
  await other.reload()
  await btn(other, '读题、分工与交接').click()
  await expect(other.getByLabel('读题人', { exact: true })).toHaveValue('乙')
  await other.setViewportSize({ width: 390, height: 844 })
  await btn(other, '切换深色').click()
  await expect(other.locator('html')).toHaveAttribute('data-theme', 'dark')
  expect(await other.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBeTruthy()
  await evidence(other, 'narrow')
  await other.close()
  clear()
})

test('服务器真实倒计时到期后进入复盘，原场记录保留', async ({ page, site }) => {
  test.setTimeout(125000)
  const clear = await prepare(page, site)
  await setup(page, 1)
  await page.getByLabel('比赛时长（分钟）').fill('1')
  const row = await start(page)
  await btn(page, '读题、分工与交接').click()
  await page.getByLabel('读题人', { exact: true }).fill('计时测试')
  await expect(page.locator('.race-panel [aria-live]')).toHaveText('已同步')
  await expect(page.locator('.race-overview')).toContainText('计时到期', { timeout: 80000 })
  const data = await (await page.request.get(site.base + 'api/contests/' + row.id)).json()
  expect(data.elapsedSeconds).toBe(60)
  expect(data.board.library.reader).toBe('计时测试')
  expect((await post(page, site, 'contests/' + row.id, { action: 'focus', ref: 'library' })).status()).toBe(
    409,
  )
  clear()
})
