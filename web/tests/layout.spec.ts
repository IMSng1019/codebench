import type { Page } from '@playwright/test'
import { btn, expect, shot, signIn, test } from './fixture'
import type { Catalog } from '../src/types'

test.use({ withoutRunner: true })

async function overflow(page: Page) {
  await page.evaluate(() => document.fonts.ready)
  return page.evaluate(() => {
    const width = document.documentElement.clientWidth
    if (document.documentElement.scrollWidth <= width + 1) return []
    const nodes = Array.from(document.querySelectorAll('main *,header.mast *'))
      .filter((el) => {
        const bound = el.getBoundingClientRect()
        return (
          bound.width > 0 &&
          (bound.right > width + 1 || bound.left < -1) &&
          !el.closest('.scroll-x,.viewport,.pop')
        )
      })
      .slice(0, 5)
      .map((el) => el.tagName + '.' + el.className + ' ' + el.clientWidth)
    return nodes.length
      ? nodes
      : ['文档宽度超出 ' + String(document.documentElement.scrollWidth - width) + ' px']
  })
}

test('逐节浏览整个目录，窄屏也能翻到每课的小测和末尾', async ({ page, site }) => {
  test.setTimeout(150000)
  const jsErrors: string[] = []
  page.on('pageerror', (e) => jsErrors.push(e.message))
  await signIn(page, site)
  const { lessons }: Catalog = await (await page.request.get(site.base + 'api/catalog')).json()
  const order = [...new Set(lessons.map((l) => l.chapter))].flatMap((c) =>
    lessons.filter((l) => l.chapter === c),
  )
  expect(order.length).toBeGreaterThanOrEqual(54)
  const wide: string[] = []
  await page.setViewportSize({ width: 320, height: 720 })
  await page.goto(site.base + '#/lesson/' + order[0].id)
  for (const [i, item] of order.entries()) {
    await expect(page.locator('.reader h1')).toHaveText(item.title)
    await expect(page.locator('.takeaway')).toContainText('？')
    await expect(page.locator('.question')).toBeVisible()
    await expect(page.locator('.read-bar .mark-button')).toBeVisible()
    await page.locator('.trace button').filter({ hasText: '前进' }).click()
    await expect(page.locator('.trace tbody tr')).toHaveCount(1)
    const escaped = await overflow(page)
    if (escaped.length) wide.push(item.id + ' ' + escaped.join(', '))
    if (i < order.length - 1) await btn(page, '下一节').click()
  }
  await expect(btn(page, '下一节')).toHaveCount(0)
  expect(jsErrors).toEqual([])
  expect(wide).toEqual([])
  const dashboard = await (await page.request.get(site.base + 'api/dashboard')).json()
  expect(dashboard.growth.xp).toBe(0)
  expect(dashboard.records).toHaveLength(0)
})

test('46 道推演题在手机宽度下都能看到选项，无需加载代码编辑器', async ({ page, site }) => {
  test.setTimeout(150000)
  await signIn(page, site)
  const problems = (await (await page.request.get(site.base + 'api/problems')).json()).local as {
    kind: string
    title: string
    id: string
  }[]
  const paper = problems.filter((p) => p.kind === 'quiz')
  expect(paper.length).toBeGreaterThanOrEqual(46)
  await page.setViewportSize({ width: 320, height: 720 })
  const issues: string[] = []
  for (const p of paper) {
    await page.goto(site.base + '#/work/' + p.id)
    await expect(page.locator('.paper .statement h1')).toHaveText(p.title)
    await expect(page.locator('.statement .question > button').first()).toBeVisible()
    await expect(page.locator('.monaco-editor')).toHaveCount(0)
    const overflowed = await page
      .locator('.statement')
      .evaluate((el) => el.scrollWidth > el.clientWidth + 1)
    if (overflowed) issues.push(p.id)
  }
  expect(issues).toEqual([])
})

test('实际打包页面在笔记本、宽屏和手机尺寸下可用，主导航不会挤出屏幕', async ({ page, site }) => {
  test.setTimeout(150000)
  await signIn(page, site)
  const pages = [
    ['today', '.focus-copy'],
    ['courses', '.course-row'],
    ['lesson/prefix', '.lesson-body h1'],
    ['map/prefix', '.skill-inspect'],
    ['growth', '.level-card'],
    ['bank', '.bank-table tbody tr'],
    ['work', '.desk-item, .work-page .empty'],
    ['work/library', '.monaco-editor'],
    ['review', '.record-card'],
    ['notebook', '.notebook-page .query'],
    ['settings', '.settings-page select'],
    ['contest', '.problem-picker'],
  ]
  const problems: string[] = []
  for (const [route, ready] of pages) {
    await page.goto(site.base + '#/' + route)
    await expect(page.locator(ready).first()).toBeVisible()
    for (const [width, height] of [
      [1366, 768],
      [1720, 950],
      [390, 844],
      [320, 720],
    ]) {
      await page.setViewportSize({ width, height })
      await page.evaluate(() => window.scrollTo(0, 0))
      const escaped = await overflow(page)
      if (escaped.length) problems.push(route + ' ' + width + ' ' + escaped.join(', '))
      if (
        width === 1366 &&
        !route.includes('work') &&
        ['today', 'courses', 'lesson/prefix', 'map/prefix', 'review', 'bank'].includes(route)
      ) {
        await shot(page, 'study-' + route.split('/')[0])
      }
    }
    await page.setViewportSize({ width: 1366, height: 768 })
  }
  expect(problems).toEqual([])
})
