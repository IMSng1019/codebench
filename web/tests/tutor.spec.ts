import { spawn } from 'node:child_process'
import { btn, waitRun } from './fixture'
import { once } from 'node:events'
import { existsSync } from 'node:fs'
import { join, resolve } from 'node:path'
import { createInterface } from 'node:readline'
import { expect, test as base, type Page } from '@playwright/test'

type LocalSite = { url: string; username: string; password: string }

async function evidence(page: Page, name: string) {
  const capture = process.env.CB_TUTOR_SCREENSHOTS
  if (capture === '1' || capture === 'review') {
    const folder = capture === 'review' ? '.cache/learning-walkthrough/final' : 'docs/screenshots'
    const path = resolve(process.cwd(), '..', folder, 'teacher-' + name + '.png')
    await page.screenshot({ path, animations: 'disabled' })
  }
}

// The only test double is the upstream model stream in the isolated Python process.
// All account, consent, quota, history, editor and memory requests use normal Django routes.
const test = base.extend<{ fixture: LocalSite }>({
  fixture: async ({}, use, info) => {
    const root = resolve(process.cwd(), '..')
    const bin = join(root, '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python')
    const args = ['-m', 'tutor.tests.browser_server']
    if (info.title.includes('真实失败用例')) args.push('--with-runner')
    if (process.env.CB_TUTOR_ISOLATED_BUILD === '1') args.push('--isolated-build')
    const child = spawn(existsSync(bin) ? bin : 'python', args, {
      cwd: root,
      stdio: ['pipe', 'pipe', 'pipe'],
      windowsHide: true,
      env: { ...process.env, PYTHONUTF8: '1' },
    })
    const exited = once(child, 'exit')
    child.stderr.on('data', (chunk) => process.stderr.write(chunk))
    const lines = createInterface({ input: child.stdout, crlfDelay: Infinity })
    try {
      const first = await lines[Symbol.asyncIterator]().next()
      if (first.done) throw new Error('AI 测试服务未启动，请检查生产静态资源和临时数据库。')
      const site: LocalSite = JSON.parse(first.value)
      if (!/^http:\/\/127\.0\.0\.1:\d+\/$/.test(site.url)) throw new Error('只允许本机临时测试服务。')
      await use(site)
    } finally {
      lines.close()
      if (child.exitCode === null) child.stdin.end('\n')
      const [code] = await exited
      expect(code, '教学测试站点未能正常退出并清理测试库').toBe(0)
    }
  },
})

async function login(page: Page, site: LocalSite) {
  await page.goto(site.url)
  await page.locator('#username').fill(site.username)
  await page.locator('#password').fill(site.password)
  await page.getByRole('button', { name: '登录', exact: true }).click()
  await page.waitForURL(site.url + '#/today')
}

async function openTeacher(page: Page, site: LocalSite) {
  await page.goto(site.url + '#/work/cooling')
  await page.getByText('AI 老师', { exact: true }).first().click()
  const panel = page.locator('.ai-teacher').first()
  await expect(panel.getByLabel('教学模型')).toContainText('本机协议测试')
  return panel
}

test('显示外站原题不会让网页成为 AI 材料，题名需单独授权', async ({ page, fixture }) => {
  const sent: string[] = []
  page.on('request', (r) => {
    if (r.url().endsWith('/api/tutor/send')) sent.push(r.url())
  })
  await page.route('https://www.luogu.com.cn/**', (route) =>
    route.fulfill({ contentType: 'text/html; charset=utf-8', body: '<p>测试网页中的题目和样例</p>' }),
  )
  await login(page, fixture)
  await page.goto(fixture.url + '#/work/P8218')
  await btn(page, '显示原题').click()
  await expect(page.frameLocator('.reading iframe').getByText('测试网页中的题目和样例')).toBeVisible()
  await btn(page, 'AI 老师').click()
  const tutor = page.locator('.ai-teacher').first()
  await tutor.getByLabel('向 AI 老师提问').fill('我还要提供哪些条件？')
  await tutor.getByRole('button', { name: /^材料/ }).click()
  const title = tutor.getByRole('checkbox', { name: '题名（不含原站网页）' })
  await expect(title).not.toBeChecked()
  await title.check()
  const preview = page.waitForRequest((r) => r.url().endsWith('/api/tutor/preview'))
  await btn(tutor, '预览发送内容').click()
  const payload = (await preview).postDataJSON()
  expect(payload.materials).toEqual([
    { kind: 'statement', label: '题名（不含原站网页）', text: '求区间和' },
  ])
  await expect(tutor.locator('.ai-confirm')).toContainText('求区间和')
  expect(JSON.stringify(payload)).not.toContain('测试网页中的题目和样例')
  expect(sent).toEqual([])
})

test('五步讲题中的选择授权、单行预览、应用与撤销', async ({ page, fixture }, info) => {
  let dispatches = 0
  const external: string[] = []
  page.on('request', (request) => {
    if (/^https?:/.test(request.url()) && !request.url().startsWith(fixture.url))
      external.push(request.url())
    if (request.url().endsWith('/api/tutor/send')) dispatches++
  })
  await login(page, fixture)
  const tutor = await openTeacher(page, fixture)
  await tutor.getByLabel('向 AI 老师提问').fill('我在单日区间上错了，第一次分歧在哪一行？')
  await tutor.getByRole('button', { name: '用我的代码讲题' }).click()
  const code = tutor.getByRole('checkbox', { name: 'main.cpp', exact: true })
  await expect(code).not.toBeChecked()
  await code.check()
  await tutor.getByRole('checkbox', { name: '题面、输入输出与范围' }).check()
  await tutor.getByRole('checkbox', { name: '样例 1', exact: true }).check()
  await tutor.getByRole('button', { name: '预览发送内容' }).click()
  await expect(tutor.locator('.ai-confirm')).toContainText('s[r] - s[l-1]')
  expect(dispatches).toBe(0)
  await tutor.getByRole('button', { name: '确认发送' }).click()
  await expect(tutor.locator('.ai-five > details')).toHaveCount(5)
  await expect(tutor.locator('.ai-five')).toContainText('O(n+q)')
  await expect(tutor.locator('.ai-five')).toContainText('设备的连续状态')
  await expect(tutor.locator('.ai-five')).not.toContainText('不存在的内容')
  expect(dispatches).toBe(1)
  expect(external).toEqual([])
  await page.setViewportSize({ width: 1680, height: 1050 })
  await page.getByRole('button', { name: '展开至全栏' }).click()
  const sections = tutor.locator('.ai-five > details')
  for (const index of [2, 3, 4]) await sections.nth(index).locator(':scope > summary').click()
  await tutor.locator('.ai-five').evaluate((el) => el.scrollIntoView({ block: 'start' }))
  await evidence(page, 'five-steps')
  const patch = tutor.locator('.ai-patch').first()
  await tutor.getByRole('button', { name: '2 修改' }).click()
  await expect(patch.locator('del')).toContainText('s[r] - s[l-1]')
  await expect(patch.locator('ins')).toContainText('s[r] - s[l]')
  await page.screenshot({ path: info.outputPath('ai-five-steps-test-provider.png') })
  await patch.getByRole('checkbox').check()
  await patch.getByRole('button', { name: '查看修正版全文' }).click()
  await expect(patch).toContainText('每个询问一行')
  await patch.evaluate((el) => el.scrollIntoView({ block: 'start' }))
  await evidence(page, 'patch-preview')
  page.once('dialog', (dialog) => dialog.accept())
  await patch.getByRole('button', { name: '应用选中修改' }).click()
  await expect(tutor.getByRole('button', { name: '撤销修改' })).toBeVisible()
  page.once('dialog', (dialog) => dialog.accept())
  await tutor.getByRole('button', { name: '撤销修改' }).click()
  await expect(tutor.getByRole('button', { name: '撤销修改' })).toHaveCount(0)
})

test('偏好本人确认，跨页面授权，撤回后不再预选', async ({ page, fixture }) => {
  await login(page, fixture)
  await page.goto(fixture.url + '#/memory')
  const memory = page.getByRole('region', { name: '长期记忆管理' })
  await memory.getByRole('button', { name: '添加记忆' }).click()
  await memory.locator('textarea').fill('更习惯从一开始编号，尽量沿用变量名。')
  await memory.getByRole('button', { name: '确认保存' }).click()
  await expect(memory.locator('.ai-memory')).toHaveCount(1)
  await evidence(page, 'memory')
  const tutor = await openTeacher(page, fixture)
  await tutor.getByRole('button', { name: /^材料/ }).click()
  const style = tutor.getByRole('checkbox', { name: /尽量沿用变量名/ })
  await expect(style).not.toBeChecked()
  await style.check()
  await tutor.getByRole('button', { name: '预览发送内容' }).click()
  await expect(tutor.locator('.ai-confirm')).toContainText('尽量沿用变量名')
  await page.goto(fixture.url + '#/memory')
  page.once('dialog', (dialog) => dialog.accept())
  await memory.getByRole('button', { name: '删除', exact: true }).click()
  await expect(memory.locator('.ai-memory')).toHaveCount(0)
  await openTeacher(page, fixture)
  await tutor.getByRole('button', { name: /^材料/ }).click()
  await expect(tutor).not.toContainText('尽量沿用变量名')
})

test('第一级提示、流中断与主动停止', async ({ page, fixture }) => {
  await login(page, fixture)
  const tutor = await openTeacher(page, fixture)
  const ask = async (mode: string) => {
    await tutor.getByLabel('讲解方式').selectOption(mode)
    await tutor.getByLabel('向 AI 老师提问').fill('应该怎样判断？')
    await tutor.getByRole('button', { name: '预览提问' }).click()
    await tutor.getByRole('button', { name: '确认发送' }).click()
  }
  await ask('hint')
  await expect(tutor.locator('.ai-prose')).toContainText('相邻的两天吗')
  await expect(tutor.locator('.ai-prose')).not.toContainText('s[')
  await ask('debug')
  await expect(tutor.locator('.ai-pair').last()).toContainText('先保留这部分回答')
  await expect(tutor.locator('.ai-pair').last()).toContainText('中断')
  await expect(tutor.getByLabel('向 AI 老师提问')).toHaveValue('应该怎样判断？')
  page.once('dialog', (dialog) => dialog.accept())
  await tutor.getByRole('button', { name: '接着讲' }).click()
  await tutor.getByRole('button', { name: '预览提问' }).click()
  await expect(tutor.locator('.ai-confirm')).toContainText('追问引用')
  await tutor.getByRole('button', { name: '确认发送' }).click()
  await expect(tutor.locator('.ai-pair').last()).toContainText('已续上之前的推导')
  await expect(tutor.getByLabel('向 AI 老师提问')).toHaveValue('')
  await ask('quiz')
  await tutor.getByRole('button', { name: '停止生成' }).click()
  await expect(tutor.getByRole('button', { name: '停止生成' })).toHaveCount(0)
})

test('管理页授权范围、用量和窄屏记忆设置', async ({ page, fixture }) => {
  await login(page, fixture)
  await page.goto(fixture.url + '#/admin/ai')
  const manager = page.getByRole('region', { name: 'AI 管理' })
  await expect(manager.getByLabel('选择模型配置')).toContainText('tutor-a')
  await expect(manager.getByLabel('选择成员')).toContainText('test-tutor')
  await expect(manager).toContainText('全站预算')
  await page.setViewportSize({ width: 1536, height: 1050 })
  await evidence(page, 'setup')
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto(fixture.url + '#/memory')
  await expect(page.getByRole('button', { name: '添加记忆' })).toBeVisible()
  expect(await page.locator('body').evaluate((node) => node.scrollWidth)).toBeLessThanOrEqual(390)
})

test('下载本人签名档案，上传同一文件并预览合并', async ({ page, fixture }, info) => {
  await login(page, fixture)
  await page.goto(fixture.url + '#/settings/archive')
  const archive = page.getByRole('region', { name: '个人数据归档' })
  await expect(archive.getByLabel('包含 AI 会话和草稿')).not.toBeChecked()
  await expect(archive.getByLabel('包含长期记忆')).not.toBeChecked()
  const download = page.waitForEvent('download')
  await archive.getByRole('button', { name: '下载 JSON 档案' }).click()
  const file = await download
  const path = info.outputPath('personal-fixture.json')
  await file.saveAs(path)
  await archive.locator('input[type=file]').setInputFiles(path)
  await archive.getByRole('button', { name: '预览合并' }).click()
  await expect(archive).toContainText('文件快照与自测')
  await expect(archive).toContainText('将新增 0 条')
  await archive.getByRole('button', { name: '核对无误，确认合并' }).click()
  await expect(archive).toContainText('已合并')
  await expect(archive).toContainText('新增 0 条')
})

test('切换协议、暂停记忆、取消上下文和屏蔽模型链接', async ({ page, fixture }) => {
  const requests: string[] = []
  page.on('request', (request) => requests.push(request.url()))
  await login(page, fixture)
  const tutor = await openTeacher(page, fixture)
  await tutor.getByLabel('教学模型').selectOption({ index: 1 })
  await tutor.getByLabel('讲解方式').selectOption('rephrase')
  await tutor.getByLabel('向 AI 老师提问').fill('请验证不可信内容，不加载任何图片。')
  await tutor.getByRole('button', { name: /^材料/ }).click()
  await tutor.getByRole('checkbox', { name: '本轮暂不使用或保存记忆' }).check()
  await tutor.getByRole('button', { name: '预览发送内容' }).click()
  await expect(tutor.locator('.ai-confirm')).toContainText('tutor-b')
  await tutor.getByRole('button', { name: '确认发送' }).click()
  await expect(tutor.locator('.ai-prose')).toContainText('浏览器安全测试')
  await expect(tutor.locator('.ai-prose img,.ai-prose a,.ai-prose script')).toHaveCount(0)
  await expect(tutor.getByRole('button', { name: '保存选段 / 记住' })).toHaveCount(0)
  expect(requests.some((url) => url.includes('blocked.invalid') || url.includes('/api/images/'))).toBe(
    false,
  )
  await tutor.getByRole('button', { name: /^材料/ }).click()
  page.once('dialog', (dialog) => dialog.accept())
  await tutor.getByRole('button', { name: '清除附件与旧上下文授权' }).click()
  await tutor.getByLabel('向 AI 老师提问').fill('下一轮只发现在的问题')
  await tutor.getByRole('button', { name: '预览提问' }).click()
  await expect(tutor.locator('.ai-confirm')).not.toContainText('浏览器安全测试')
})

test('管理员确认后才试连，撤权时学生端不继续请求', async ({ page, fixture }) => {
  await login(page, fixture)
  await page.goto(fixture.url + '#/admin/ai')
  const admin = page.getByRole('region', { name: 'AI 管理' })
  const calls: string[] = []
  page.on('request', (request) => {
    if (request.url().endsWith('/api/tutor/admin/probe')) calls.push(request.postData() || '')
  })
  page.once('dialog', (dialog) => dialog.dismiss())
  await admin.getByRole('button', { name: '测试连接' }).click()
  expect(calls).toHaveLength(0)
  page.once('dialog', (dialog) => dialog.accept())
  await admin.getByRole('button', { name: '测试连接' }).click()
  await expect(admin.getByText('OK', { exact: true })).toBeVisible()
  expect(calls).toHaveLength(1)
  expect(calls[0]).not.toContain('main.cpp')
  page.once('dialog', (dialog) => dialog.accept())
  await admin.getByRole('button', { name: '验证五步讲题' }).click()
  await expect(admin).toContainText('识别到 5 / 5 个步骤')
  await admin.getByRole('switch', { name: '允许使用 AI 老师' }).uncheck()
  await admin.getByRole('button', { name: '保存成员设置' }).click()
  await expect(admin).toContainText('的模型授权与个人额度')
  await page.goto(fixture.url + '#/work/cooling')
  await page.locator('button.ai-tab').click()
  const tutor = page.locator('.ai-teacher')
  await expect(tutor).toContainText('尚未获得 AI 权限')
  await expect(tutor.getByRole('button', { name: '用我的代码讲题' })).toBeDisabled()
})

test('关闭老师面板保留草稿，配额展示剩余和重置时间', async ({ page, fixture }) => {
  await login(page, fixture)
  const tutor = await openTeacher(page, fixture)
  await tutor.getByLabel('向 AI 老师提问').fill('请帮我理解单日为什么没有相邻对。')
  await expect(tutor).toContainText('草稿已存')
  await page.getByRole('button', { name: '收起老师' }).click()
  await page.locator('button.ai-tab').click()
  await expect(tutor.getByLabel('向 AI 老师提问')).toHaveValue('请帮我理解单日为什么没有相邻对。')
  await tutor.getByTitle('查看个人额度').click()
  await expect(tutor).toContainText('今日可用 30 / 30 次')
  await expect(tutor).toContainText('本月可用 300 / 300 次')
  await expect(tutor.locator('.ai-quota').getByText(/重置/)).toHaveCount(2)
})

test('两个页面编辑同一提问，不静默覆盖新版本', async ({ page, fixture }) => {
  await login(page, fixture)
  const original = await openTeacher(page, fixture)
  const field = original.getByLabel('向 AI 老师提问')
  await field.fill('原问题')
  await expect(original).toContainText('草稿已存')
  const second = await page.context().newPage()
  const remote = await openTeacher(second, fixture)
  await expect(remote.getByLabel('向 AI 老师提问')).toHaveValue('原问题')
  await remote.getByLabel('向 AI 老师提问').fill('另一页面的新问题')
  await expect(remote).toContainText('草稿已存')
  await field.fill('我的独立想法')
  await expect(original).toContainText('另一设备已更新草稿')
  await expect(field).toHaveValue('我的独立想法')
  await original.getByRole('button', { name: '读取站内草稿' }).click()
  await expect(field).toHaveValue('另一页面的新问题')
  await field.fill('我的新版本')
  await expect(original).toContainText('草稿已存')
  await remote.getByLabel('向 AI 老师提问').fill('保留在独立会话')
  await remote.getByRole('button', { name: '另存为新会话' }).click()
  await expect(remote).toContainText('草稿已存')
  await remote.getByRole('button', { name: '会话', exact: true }).click()
  await expect(remote.locator('.ai-thread-list button')).toHaveCount(2)
  await second.close()
})

test('真实失败用例经预览授权，五步讲解后只在副本复测', async ({ page, fixture }) => {
  test.skip(process.env.CB_E2E_RUNNER !== '1', '需要本机专用隔离节点')
  test.setTimeout(110000)
  page.setDefaultTimeout(18000)
  await login(page, fixture)
  await page.goto(fixture.url + '#/work/cooling')
  const sample = page.locator('.program-bar .primary')
  const failed = await waitRun(page, sample)
  expect(failed.verdict).toBe('WA')
  const head = await (await page.request.get(fixture.url + 'api/snapshots/' + failed.snapshot)).json()
  expect(head.files['main.cpp']).toContain('s[r] - s[l-1]')
  await btn(page.locator('.cb-runs'), '问 AI 老师').click()
  const tutor = page.locator('.ai-teacher').first()
  await expect(tutor.getByLabel('教学模型')).toContainText('本机协议测试')
  await btn(tutor, '返回').click()
  await tutor.getByLabel('向 AI 老师提问').fill('结合这次实际失败解释边界，只改必须的一处。')
  await btn(tutor, '用我的代码讲题').click()
  await tutor.getByRole('checkbox', { name: 'main.cpp', exact: true }).check()
  const result = tutor.getByRole('checkbox', { name: /· v1/ }).first()
  await result.check()
  await btn(tutor, '预览发送内容').click()
  await expect(tutor.locator('.ai-confirm')).toContainText('本站自测')
  await expect(tutor.locator('.ai-confirm')).toContainText('WA')
  await btn(tutor, '确认发送').click()
  await expect(tutor.locator('.ai-five > details')).toHaveCount(5)
  const patch = tutor.locator('.ai-patch').first()
  await patch.getByRole('checkbox').check()
  await btn(patch, '查看修正版全文').click()
  page.once('dialog', (d) => d.accept())
  await btn(patch, '在副本上测试').click()
  await expect(page).toHaveURL(/#\/work\/w\d+$/)
  await expect(tutor).toHaveCount(0)
  const passed = await waitRun(page, btn(page, '站内检测'))
  expect(passed.verdict).toBe('PASS')
  const copy = await (await page.request.get(fixture.url + 'api/snapshots/' + passed.snapshot)).json()
  expect(copy.workspace).not.toBe(head.workspace)
  expect(copy.files['main.cpp']).toBe(head.files['main.cpp'].replace('s[r] - s[l-1]', 's[r] - s[l]'))
  const original = await (await page.request.get(fixture.url + 'api/snapshots/' + failed.snapshot)).json()
  expect(original.files).toEqual(head.files)
  await page.locator('.finish-action').click()
  await expect(page.getByRole('dialog')).toContainText('已采纳修正')
  await btn(page, '保存复盘').click()
  await expect(page.locator('.record-card .badge').first()).toHaveText('提示后完成')
  await expect(page.locator('.record-card')).toContainText('已采纳修正')
  await page.goto(fixture.url + '#/growth')
  await expect(page.locator('.level-card')).toContainText('0 XP')
})

test('应用响应被延迟时新增的修改不被 AI 覆盖', async ({ page, fixture }) => {
  await login(page, fixture)
  const panel = await openTeacher(page, fixture)
  await panel.getByLabel('向 AI 老师提问').fill('请保留原变量。')
  await btn(panel, '用我的代码讲题').click()
  await panel.getByRole('checkbox', { name: 'main.cpp', exact: true }).check()
  await btn(panel, '预览发送内容').click()
  await btn(panel, '确认发送').click()
  const patch = panel.locator('.ai-patch').first()
  await patch.getByRole('checkbox').check()
  await btn(patch, '查看修正版全文').click()
  let send!: () => void, arrived!: () => void
  const release = new Promise<void>((done) => {
    send = done
  })
  const stored = new Promise<void>((done) => {
    arrived = done
  })
  await page.route(
    '**/api/tutor/turns/*',
    async (route) => {
      const response = await route.fetch()
      arrived()
      await release
      await route.fulfill({ response })
    },
    { times: 1 },
  )
  page.once('dialog', (d) => d.accept())
  await btn(patch, '应用选中修改').click()
  await stored
  await page.locator('.monaco-editor').first().getByRole('textbox').focus()
  await page.keyboard.press('Control+End')
  await page.keyboard.insertText('// preserve this edit')
  send()
  await expect(page.locator('.unsynced')).toContainText('另一设备')
  await expect(page.locator('.view-lines')).toContainText('preserve this edit')
  await btn(page, '比较版本').click()
  await expect(page.getByRole('dialog')).toContainText('preserve this edit')
})
