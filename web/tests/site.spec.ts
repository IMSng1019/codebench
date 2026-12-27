import { randomUUID } from 'node:crypto'
import { btn, expect, signIn, shot, test, enterCode } from './fixture'
import type { Page } from '@playwright/test'

async function openLibrary(page: Page, base: string) {
  await page.goto(base + '#/work/library')
  await expect(page.locator('.monaco-editor').first()).toBeVisible()
}
async function fillStudent(page: Page, base: string, token: string, student: string, password: string) {
  await page.goto(base)
  await btn(page, '有邀请码，创建账号').click()
  await page.locator('input[name=token]').fill(token)
  await page.fill('#username', student)
  await page.fill('#password', password)
  await btn(page, '创建账号').click()
  await expect(page.locator('.today-grid')).toBeVisible()
}

test('邀请、设备间冲突、旧版本恢复与账号隔离', async ({ browser, page, site }) => {
  await signIn(page, site)
  await page.goto(site.base + '#/admin')
  await btn(page, '签发邀请').click()
  await btn(page, '生成邀请码').click()
  const token = await page.locator('dialog code').innerText()
  await btn(page, '关闭').click()
  const peer = await browser.newPage()
  const second = await browser.newPage()
  for (const tab of [page, peer, second]) {
    tab.on('pageerror', (err) => console.error('Page error', err.message.slice(0, 160)))
    tab.on('requestfailed', (r) => {
      if (r.failure()?.errorText !== 'net::ERR_ABORTED')
        console.error('Request failed', new URL(r.url()).pathname, r.failure()?.errorText)
    })
  }
  const password = randomUUID()
  try {
    await fillStudent(peer, site.base, token, 'jun', password)
    await signIn(second, site, 'jun', password)
    await Promise.all([openLibrary(peer, site.base), openLibrary(second, site.base)])
    const original = '// first revision\nint main() { return 17; }\n'
    await enterCode(peer, original)
    const input = second.locator('.monaco-editor').first().getByRole('textbox')
    await input.focus()
    await second.keyboard.press('Control+a')
    await second.keyboard.insertText('int main() { return 23; }')
    await second.keyboard.press('Control+s')
    await expect(second.locator('.unsynced')).toContainText('另一设备')
    await second.goBack()
    await expect(second).toHaveURL(/#\/work\/library$/)
    await expect(second.locator('.view-lines')).toContainText('return 23')
    await btn(second, '比较版本').click()
    await expect(second.locator('dialog')).toContainText('first revision')
    await btn(second, '放弃本地改动，载入新版').click()
    await expect(second.locator('.view-lines')).toContainText('first revision')
    await second.reload()
    await expect(second.locator('.view-lines')).toContainText('first revision')
    await btn(second, '版本历史').click()
    await second.getByLabel('选择历史版本').selectOption({ index: 2 })
    await btn(second, '恢复为新版本').click()
    await expect(second.locator('.sync-state')).toContainText('v3')
    await expect(second.locator('.view-lines')).not.toContainText('first revision')
    await btn(peer, '个人菜单').click()
    await expect(peer.getByText('管理中心')).toHaveCount(0)
    await btn(peer, '退出登录').click()
    await expect(peer.locator('#username')).toBeVisible()
    await peer.goBack()
    await expect(peer.locator('.monaco-editor')).toHaveCount(0)
    await page.bringToFront()
    await openLibrary(page, site.base)
    await expect(page.locator('.view-lines')).not.toContainText('first revision')
  } finally {
    await peer.context().close()
    await second.context().close()
  }
})

test('题号别名、中文 Markdown 和公式、手工配对、拦截远端资源', async ({ page, site }) => {
  const external: string[] = []
  page.on('request', (r) => {
    if (r.url().startsWith('http') && !r.url().startsWith(site.base)) external.push(r.url())
  })
  await signIn(page, site)
  await btn(page, '题库').click()
  await btn(page, '添加题目').click()
  await page
    .getByPlaceholder('P8218、CF 474B、oj7.cn/d/…/p/…')
    .fill('https://codeforces.com/contest/474/problem/B?hidden=remove')
  await btn(page, '核对题目').click()
  await expect(page.locator('dialog a')).toHaveAttribute(
    'href',
    'https://codeforces.com/problemset/problem/474/B',
  )
  await btn(page, '确认打开').click()
  await btn(page, '粘贴题面或导入文件').click()
  await page
    .locator('dialog textarea')
    .fill(
      '# 自有导入演练\n## 描述\n求 $a_i^2$。\n\n![do not load](https://external.invalid/image.png)\n<script>document.title="test"</script>\n## 输入格式\n一个数字\n## 输出格式\n一个结果\n## 样例输入 1\n2\n## 样例输出 1\n4\n## 样例输入 2\n3\n## 样例输出 2\n9',
    )
  await btn(page, '识别分区与样例').click()
  await expect(page.getByLabel('样例名')).toHaveCount(2)
  await btn(page, '预览编辑结果').click()
  await expect(page.locator('dialog .katex')).toBeVisible()
  await btn(page, '确认保存为私有版本').click()
  await expect(page.locator('.statement h1')).toHaveText('自有导入演练')
  await enterCode(page, '// private draft\nint main() {}\n')
  await page.goto(site.base + '#/work')
  await btn(page, '从题号开始').click()
  await page.locator('dialog input').fill('CF 474B')
  await btn(page, '核对题目').click()
  await btn(page, '确认打开').click()
  await expect(page.locator('.view-lines')).toContainText('private draft')
  await expect(page.locator('.statement .sample-unit')).toHaveCount(2)
  await expect(page.locator('.statement .katex')).toBeVisible()
  await expect(page.locator('.statement img')).toHaveCount(0)
  expect(external).toEqual([])
})

test('离线保存重试、分隔线、切换明暗与窄屏状态', async ({ page, site }) => {
  await signIn(page, site)
  await openLibrary(page, site.base)
  const pane = page.getByRole('separator', { name: '题面宽度' })
  await expect(pane).toHaveAttribute('aria-valuenow', '42')
  await pane.press('ArrowRight')
  await expect(pane).toHaveAttribute('aria-valuenow', '44')
  await expect
    .poll(async () => (await (await page.request.get(site.base + 'api/session')).json()).user.prefs.split)
    .toBe(44)
  await page.reload()
  await expect(pane).toHaveAttribute('aria-valuenow', '44')
  await pane.dblclick()
  await expect(pane).toHaveAttribute('aria-valuenow', '42')
  await page.context().setOffline(true)
  await page.locator('.monaco-editor').first().getByRole('textbox').focus()
  await page.keyboard.press('Control+a')
  await page.keyboard.insertText('int main() { return 42; }')
  await expect(page.locator('.unsynced')).toContainText('网络中断')
  await page.context().setOffline(false)
  await expect(page.locator('.sync-state')).toContainText('已同步')
  await expect(page.locator('.sync-state')).toContainText('v2')
  await btn(page, '切换深色').click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await page.setViewportSize({ width: 1720, height: 950 })
  await expect(page.locator('.view-lines')).toContainText('return 42')
  await shot(page, 'wide-dark')
  await page.setViewportSize({ width: 390, height: 844 })
  const tabs = page.locator('.mobile-tools')
  await btn(tabs, '代码').click()
  await expect(page.locator('.view-lines')).toContainText('return 42')
  await btn(tabs, '自测').click()
  await expect(page.locator('.cb-runs')).toBeVisible()
  await btn(tabs, '题面').click()
  await expect(page.locator('.statement')).toContainText('图书馆的借还记录')
  await shot(page, 'mobile')
  expect(await page.evaluate(() => document.body.scrollWidth)).toBe(390)
})

test('独立检测确认求助，保留此前草稿与尝试', async ({ page, site }) => {
  await signIn(page, site)
  await page.goto(site.base + '#/map/prefix')
  await btn(page, '独立检测').click()
  await expect(page.locator('.restricted')).toContainText('独立检测')
  await enterCode(page, '// initial thought\nint main() { return 0; }\n')
  await btn(page, 'AI 老师').click()
  await btn(page, '继续独立思考').click()
  await expect(page.locator('.cb-ai')).toHaveCount(0)
  await btn(page, '申请帮助').click()
  await btn(page, '确认转入练习').click()
  await expect(page.locator('.read-tabs')).toContainText('课程')
  await expect(page.locator('.view-lines')).toContainText('initial thought')
  await page.getByText('逐级提示与解析').click()
  await page.getByRole('button', { name: /提示 1/ }).click()
  await expect(page.locator('.statement details .predict')).toHaveCount(1)
  await page.goto(site.base + '#/review')
  await expect(page.locator('.record-list')).toContainText('已转练习')
  await expect(page.locator('.record-list')).toContainText('进行中')
})

test('复制只写剪贴板，原题只发起无参数无来源的 GET，禁止任何 OJ 代交', async ({ page, site }) => {
  const outgoing: { url: string; method: string; referer?: string; body: string | null }[] = []
  await page
    .context()
    .grantPermissions(['clipboard-read', 'clipboard-write'], { origin: new URL(site.base).origin })
  await page.context().route('**/*', async (route) => {
    const request = route.request()
    if (!request.url().startsWith('http') || request.url().startsWith(site.base)) return route.continue()
    outgoing.push({
      url: request.url(),
      method: request.method(),
      referer: request.headers().referer,
      body: request.postData(),
    })
    // Never contact an external judge during browser acceptance.
    await route.abort()
  })
  await signIn(page, site)
  await page.goto(site.base + '#/work/474%2FB')
  const answer = '// source must stay at home\nint main(){}\n'
  await enterCode(page, answer)
  await btn(page, '复制代码').click()
  expect((await page.evaluate(() => navigator.clipboard.readText())).replaceAll('\r', '')).toBe(answer)
  expect(outgoing).toEqual([])
  await page.locator('.project-actions').getByRole('link', { name: '打开原题' }).click()
  await expect.poll(() => outgoing.length).toBe(1)
  expect(outgoing[0]).toEqual({
    url: 'https://codeforces.com/problemset/problem/474/B',
    method: 'GET',
    referer: undefined,
    body: null,
  })
})

test('修改经验规则只影响新事件，保留已学技能，固定诊断和目标切换均可见', async ({ page, site }) => {
  await signIn(page, site)
  await page.goto(site.base + '#/lesson/prefix')
  const grade = async () => {
    await page.locator('.question button').filter({ hasText: '空和' }).click()
    await btn(page, '检查答案').click()
    await expect(page.locator('.question')).toContainText('回答正确')
  }
  await grade()
  await page.goto(site.base + '#/admin/rewards')
  await page.getByLabel('通过理解检查').fill('9')
  await btn(page, '保存新规则').click()
  await expect(page.locator('.card')).toContainText('版本 2')
  await page.goto(site.base + '#/lesson/prefix')
  await grade()
  await page.goto(site.base + '#/growth')
  await expect(page.locator('.level-card')).toContainText('5 XP')
  await expect(page.locator('.score-row')).toHaveCount(1)
  await page.goto(site.base + '#/settings')
  await page.getByLabel('学习目标').selectOption('fundamentals')
  await btn(page, '保存设置').click()
  await expect(page.locator('.flash')).toContainText('设置已同步')
  await page.goto(site.base + '#/map/prefix')
  await expect(page.locator('.page-title')).toContainText('夯实实现基础')
  await expect(page.locator('.skill-inspect h2')).toHaveText('前缀和')
  await btn(page, '全部知识').click()
  await expect(page.locator('.map-node')).toHaveCount(54)
  await btn(page, '按章节').click()
  await expect(page.locator('.chapter-grid')).toContainText('动态规划')
})

test('只恢复一个目录，保留另一文件的新内容与逐文件光标', async ({ page, site }) => {
  await signIn(page, site)
  await openLibrary(page, site.base)
  await btn(page, '文件树').click()
  await btn(page, '新建文件').click()
  await page.getByLabel('工作区相对路径').fill('inc/header.hpp')
  await btn(page, '确认保存').click()
  await expect(page.locator('.editor-tab.current')).toContainText('header.hpp')
  await enterCode(page, '#pragma once\nconst int value=17;\n')
  const saved = Number((await page.locator('.sync-state .mono').innerText()).slice(1))
  await btn(page.locator('.file-tree'), 'main.cpp').click()
  await enterCode(page, '// new version of main\nint main(){}\n')
  await btn(page, 'inc 操作').click()
  await btn(page, '移除文件或目录').click()
  await btn(page, '确认移除').click()
  await expect(page.locator('.file-tree')).not.toContainText('header.hpp')
  await expect(page.locator('.sync-state')).toContainText('已同步')
  await btn(page, '版本历史').click()
  const dialog = page.getByRole('dialog')
  const options = dialog.getByLabel('选择历史版本').locator('option')
  const old = options.filter({ hasText: 'v' + saved + ' · ' }).first()
  await dialog.getByLabel('选择历史版本').selectOption((await old.getAttribute('value')) || '')
  await dialog.getByText('只恢复选中的文件或目录').click()
  await dialog.getByLabel('inc/', { exact: true }).check()
  await btn(dialog, '恢复所选 1 项').click()
  await expect(page.locator('.file-tree')).toContainText('header.hpp')
  await expect(page.locator('.view-lines')).toContainText('new version of main')
  await btn(page.locator('.file-tree'), 'header.hpp').click()
  await expect(page.locator('.view-lines')).toContainText('value=17')
  await page.locator('.monaco-editor').first().getByRole('textbox').focus()
  await page.keyboard.press('Control+Home')
  await page.keyboard.press('ArrowDown')
  await page.keyboard.press('ArrowRight')
  await expect(page.locator('.status-line')).toContainText('行 2，列 2')
  const pos = page.waitForResponse(
    (r) =>
      r.url().endsWith('/api/workspaces/view') &&
      r.request().postDataJSON().view.active === 'inc/header.hpp',
  )
  await pos
  await page.reload()
  await expect(page.locator('.editor-tab.current')).toContainText('header.hpp')
  await expect(page.locator('.status-line')).toContainText('行 2，列 2')
})

test('同一浏览器其他标签页开始正式比赛时立即移除老师与旧稿', async ({ page, site }) => {
  await signIn(page, site)
  await openLibrary(page, site.base)
  await btn(page, 'AI 老师').click()
  await expect(page.locator('.teacher-body')).toBeVisible()
  const other = await page.context().newPage()
  await other.goto(site.base + '#/contest')
  await btn(other, '正式比赛').click()
  await other
    .locator('.problem-picker')
    .getByRole('button', { name: /图书馆的借还记录/ })
    .click()
  await btn(other, '开始计时').click()
  await expect(page.locator('.restricted')).toBeVisible({ timeout: 4000 })
  await expect(page.locator('.teacher-body')).toHaveCount(0)
  await expect(page.locator('.read-tabs')).not.toContainText('AI 老师')
  await expect(page.locator('.monaco-editor').first()).toBeVisible()
  await other.close()
})

test('编辑器资源离线时切到纯文本，保存的代码可由 Monaco 重开', async ({ page, site }) => {
  await page.route('**/assets/CodeEditor-*.js', (route) => route.abort())
  await signIn(page, site)
  await page.goto(site.base + '#/work/library')
  const input = page.getByLabel('基础文本编辑', { exact: true })
  await expect(input).toBeVisible()
  await input.fill('int main(){ return 93; }')
  await expect(page.locator('.sync-state')).toContainText('v2')
  await page.unroute('**/assets/CodeEditor-*.js')
  await page.reload()
  await expect(page.locator('.view-lines')).toContainText('return 93')
})

test('跨设备继续与跨账号切换不泄露前一个学生的内容', async ({ page, site }) => {
  await signIn(page, site)
  await page.goto(site.base + '#/admin')
  await btn(page, '签发邀请').click()
  await btn(page, '生成邀请码').click()
  const token = await page.locator('dialog code').innerText()
  await btn(page, '关闭').click()
  await openLibrary(page, site.base)
  await enterCode(page, '// owner private note\nint main(){}\n')
  const tab = await page.context().newPage()
  await tab.goto(site.base + '#/today')
  await btn(tab, '个人菜单').click()
  await btn(tab, '退出登录').click()
  await expect(page.locator('#username')).toBeVisible()
  await fillStudent(tab, site.base, token, 'xiaowen', randomUUID())
  await expect(page.locator('.person')).toContainText('xiaowen')
  await page.goBack()
  await openLibrary(page, site.base)
  await expect(page.locator('.view-lines')).not.toContainText('owner private note')
  await expect(page.locator('.sync-state')).toContainText('v1')
  await tab.close()
})
