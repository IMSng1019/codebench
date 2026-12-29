// Standalone release check for the isolated machine-local HTTPS smoke project.
// Neither real credentials nor a public endpoint are accepted as CLI arguments.
const fs = require('node:fs')
const path = require('node:path')
const https = require('node:https')
const crypto = require('node:crypto')
const assert = require('node:assert/strict')
const { chromium } = require('../web/node_modules/playwright')
const origin = 'https://localhost:18443'
const local = path.resolve(__dirname, '../.private/offline-check')
const read = (name) => fs.readFileSync(path.join(local, name))
async function pinnedKey() {
  return await new Promise((resolve, reject) => {
    const req = https.get(
      origin + '/healthz',
      {
        ca: read('compose-ca.crt'),
        family: 4,
        timeout: 10000,
        rejectUnauthorized: true,
      },
      (response) => {
        assert.equal(response.statusCode, 200)
        assert(response.socket.authorized)
        const cert = response.socket.getPeerX509Certificate()
        const spki = cert.publicKey.export({ type: 'spki', format: 'der' })
        response.resume()
        resolve(crypto.createHash('sha256').update(spki).digest('base64'))
      },
    )
    req.on('error', reject)
  })
}
async function check() {
  // Trust only the ephemeral certificate already verified above. Do not change
  // the OS CA list or the user's browser settings.
  const pin = await pinnedKey()
  const browser = await chromium.launch({
    channel: process.platform === 'win32' ? 'msedge' : 'chromium',
    headless: true,
    args: ['--ignore-certificate-errors-spki-list=' + pin],
  })
  try {
    const context = await browser.newContext({ viewport: { width: 1366, height: 768 }, locale: 'zh-CN' })
    const page = await context.newPage()
    const issues = []
    page.setDefaultTimeout(12000)
    await page.route('**/*', (r) => {
      const url = r.request().url()
      if (!url.startsWith('http') || url.startsWith(origin + '/')) return r.continue()
      issues.push('unexpected origin')
      return r.abort()
    })
    page.on('pageerror', (e) => issues.push(e.name))
    page.on('response', (res) => {
      if (res.status() >= 400) issues.push(res.status() + ' ' + new URL(res.url()).pathname)
    })
    const response = await page.goto(origin + '/')
    assert.equal(response.status(), 200)
    await page.locator('#username').fill('local-smoke')
    await page.locator('#password').fill(read('compose-smoke.key').toString('utf8').trim())
    await page.getByRole('button', { name: '登录', exact: true }).click()
    await page.locator('.today-grid').waitFor()
    const session = (await context.cookies()).find((c) => c.name === '__Host-cbs')
    assert(session && session.secure && session.httpOnly && session.sameSite === 'Strict')
    const button = (name) => page.getByRole('button', { name, exact: true })
    await page.goto(origin + '/#/lesson/prefix')
    assert.equal(await page.getByLabel('我的手算和思路').inputValue(), '7 本')
    await button('标为已完成').click()
    await button('取消完成').waitFor()
    await page.reload()
    await button('取消完成').waitFor()
    await button('下一节').click()
    await page.locator('.lesson-body h1').filter({ hasText: '差分与批量修改' }).waitFor()
    await page.goto(origin + '/#/work/adjacent-pairs')
    await page.locator('.paper .statement .question').waitFor()
    assert.equal(await page.locator('.monaco-editor').count(), 0)
    await page.locator('.question > button').nth(1).click()
    await button('检查答案').click()
    await page.locator('.question').filter({ hasText: '回答正确' }).waitFor()
    await page.goto(origin + '/#/work/P8218')
    await page.locator('.monaco-editor').first().waitFor()
    await page.getByText('未配置隔离节点', { exact: false }).waitFor()
    const image = page.locator('.statement img')
    await image.waitFor()
    assert(await image.evaluate((i) => i.complete && i.naturalWidth > 0))
    assert((await page.locator('.view-lines').first().innerText()).includes('common.hpp'))
    await page.getByRole('button', { name: '版本历史' }).click()
    await page.locator('dialog').waitFor()
    await page.getByRole('button', { name: '关闭', exact: true }).click()
    await page.getByRole('button', { name: '个人菜单' }).click()
    await page.getByRole('button', { name: '退出登录' }).click()
    await page.locator('#username').waitFor()
    assert.deepEqual(issues, [])
    console.log(
      'Packaged HTTPS browser verified: pinned local TLS, secure cookie, restored study draft, mark, next lesson, paper quiz, Monaco, image, version history, unavailable runner, logout, no external requests.',
    )
  } finally {
    await browser.close()
  }
}
check().catch((e) => {
  console.error(e.message)
  process.exitCode = 1
})
