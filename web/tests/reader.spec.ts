import { btn, expect, signIn, test, shot } from './fixture'
import type { Page } from '@playwright/test'
const answer = (p: Page) => p.getByLabel('我的手算和思路')
const saved = async (page: Page) => expect(page.locator('.draft-sync').first()).toContainText('已保存')

test('手算、阅读位置和二分演示能跨页接上，改区间时解释跟着变', async ({ page, site }) => {
  await signIn(page, site)
  await page.goto(site.base + '#/lesson/prefix')
  await answer(page).fill('第二到第四天共 7 本')
  await btn(page, '算下一格').click()
  await btn(page, '算下一格').click()
  await page.getByLabel('区间左端点').selectOption('1')
  await page.getByLabel('区间右端点').selectOption('2')
  await expect(page.locator('.prefix-demo em')).toHaveText('1 − 0 = 1')
  await expect(page.locator('.prefix-demo')).toContainText('第 1 天')
  await btn(page, '下一节').click()
  await expect(page.locator('.lesson-body h1')).toHaveText('差分与批量修改')
  await btn(page, '上一节').click()
  await expect(answer(page)).toHaveValue('第二到第四天共 7 本')
  await expect(page.locator('.prefix-demo em')).toHaveText('1 − 0 = 1')
  await btn(page, '跳到小测').click()
  await expect(page.locator('.question')).toBeInViewport()
  await saved(page)
  await page.reload()
  await btn(page, '继续上次的小测').click()
  await expect(page.locator('.question')).toBeInViewport()
  await page.goto(site.base + '#/lesson/binary')
  await page.getByLabel('二分条件').selectOption('last')
  await page.getByLabel('查找的数').selectOption('3')
  await btn(page, '下一步').click()
  await saved(page)
  await page.reload()
  await expect(page.getByLabel('二分条件')).toHaveValue('last')
  await expect(page.getByLabel('查找的数')).toHaveValue('3')
  await expect(page.locator('.binary-demo')).toContainText('第 5 个数')
  await btn(page, '下一步').click()
  await btn(page, '下一步').click()
  await expect(page.locator('.binary-demo')).toContainText('位置是 4')
  await saved(page)
  await shot(page, 'binary-walk')
})

test('离线手算不消失，重连后继续同步，快速输入不被旧请求覆盖', async ({ page, site }) => {
  await signIn(page, site)
  await page.goto(site.base + '#/lesson/prefix')
  await expect(answer(page)).toBeVisible()
  await page.context().setOffline(true)
  await answer(page).fill('先写在本页')
  await expect(page.locator('.draft-sync')).toContainText('尚未同步')
  await expect(answer(page)).toHaveValue('先写在本页')
  await page.context().setOffline(false)
  await saved(page)
  let release!: () => void
  const block = new Promise<void>((resolve) => {
    release = resolve
  })
  let hold = true
  await page.route('**/api/lesson/step', async (route) => {
    if (hold) {
      hold = false
      await block
    }
    await route.continue()
  })
  const sending = page.waitForRequest('**/api/lesson/step')
  await answer(page).fill('草稿一')
  await sending
  await answer(page).fill('最后的版本')
  await btn(page, '前进').click()
  release()
  await saved(page)
  await page.reload()
  await expect(answer(page)).toHaveValue('最后的版本')
  await expect(page.locator('.trace tbody tr')).toHaveCount(1)
})

test('两台设备的手算发生冲突时可以对照，主动选择替换或放弃本页', async ({ page, browser, site }) => {
  const second = await browser.newPage()
  try {
    for (const tab of [page, second]) {
      await signIn(tab, site)
      await tab.goto(site.base + '#/lesson/prefix')
      await expect(answer(tab)).toBeVisible()
    }
    await answer(page).fill('第一台的 7')
    await saved(page)
    await answer(second).fill('第二台的 8')
    await expect(second.locator('.draft-conflict')).toContainText('第一台的 7')
    await expect(answer(second)).toHaveValue('第二台的 8')
    await btn(second, '下一节').click()
    await expect(second.locator('.lesson-body h1')).toHaveText('前缀和')
    await btn(second, '保留本页手算').click()
    await saved(second)
    await answer(page).fill('另一份修改')
    await expect(page.locator('.draft-conflict')).toContainText('第二台的 8')
    await btn(page, '采用已同步的手算').click()
    await expect(answer(page)).toHaveValue('第二台的 8')
    await page.reload()
    await expect(answer(page)).toHaveValue('第二台的 8')
  } finally {
    await second.context().close()
  }
})

test('刚写完手算就开始独立检测，先保存再收起课程和手算', async ({ page, site }) => {
  await signIn(page, site)
  await page.goto(site.base + '#/lesson/prefix')
  await answer(page).fill('开始检测前的手算')
  await btn(page, '我真的会了吗').click()
  await expect(page.locator('.restricted')).toContainText('独立检测')
  await expect(page.locator('body')).not.toContainText('开始检测前的手算')
  await page.locator('.finish-action').click()
  await btn(page, '时间到了，保留进度').click()
  await expect(page.locator('.today-grid')).toBeVisible()
  await btn(page, '复盘').click()
  await expect(page.locator('.record-card')).toContainText('已暂停')
  await page.goto(site.base + '#/lesson/prefix')
  await expect(answer(page)).toHaveValue('开始检测前的手算')
})
