import { test, expect, btn, signIn, shot, enterCode, waitRun } from './fixture'
import type { Page } from '@playwright/test'

const cord = String.raw`#include <bits/stdc++.h>
using namespace std;
int main(){
    int n;
    long long k;
    cin >> n >> k;
    vector<int> a(n);
    for(int &v : a) cin >> v;
    long long left = 0, right = *max_element(a.begin(),a.end()) + 1LL;
    while (right - left > 1) {
        long long len = (left + right) / 2, count = 0;
        for (int v : a) count += v / len;
        if (count >= k) left = len;
        else right = len;
    }
    cout << left << '\n';
}
`
const printers = String.raw`#include <bits/stdc++.h>
using namespace std;
int main() {
    long long n, k;
    cin >> n >> k;
    vector<long long> period(n);
    for(auto &x : period) cin >> x;
    long long l=0, r=*min_element(period.begin(),period.end()) * k;
    while(l < r){
        long long m = l + (r-l)/2;
        long long copies = 0;
        for (auto p : period) {
            copies += m/p;
            if(copies >= k) break;
        }
        if (copies >= k) r=m;
        else l=m+1;
    }
    cout << l << '\n';
}
`
async function submit(page: Page, code: string) {
  await enterCode(page, code)
  const result = await waitRun(page, btn(page, '站内检测'))
  expect(result.verdict).toBe('PASS')
  await page.locator('.finish-action').click()
  await page.getByLabel('解释依据').check()
  await page
    .getByPlaceholder('哪一步保证了正确性？')
    .fill('若容量已经足够，继续增大也必然足够。维护可行边界并使区间严格缩小。')
  await btn(page, '交卷并复盘').click()
  await expect(page.locator('.record-card')).toContainText('独立完成')
}

test('只访问本站学习二分答案，跨日后关闭旧稿、独立完成并取得掌握证据', async ({ page, browser, site }) => {
  test.skip(process.env.CB_E2E_RUNNER !== '1', '需要本机专用隔离节点')
  test.setTimeout(120000)
  const foreign: string[] = []
  async function local(input: Page) {
    await input.route('**/*', (route) => {
      const url = route.request().url()
      if (url.startsWith('http') && !url.startsWith(site.base)) {
        foreign.push(url)
        return route.abort()
      }
      return route.continue()
    })
  }
  await local(page)
  await signIn(page, site)
  await page.goto(site.base + '#/lesson/binary-answer')
  await btn(page, '贪心选择与交换论证').click()
  await expect(page.locator('dialog')).toContainText('先修速查')
  await btn(page, '关闭').click()
  await expect(page.locator('.pitfall')).toContainText('容量至少为 10')
  await btn(page, '前进').click()
  await page.locator('.question button').filter({ hasText: '可行右端' }).click()
  await btn(page, '检查答案').click()
  await expect(page.locator('.question')).toContainText('回答正确')
  await btn(page, '打开带注释的示例副本').click()
  await expect(page.locator('.statement h1')).toContainText('按顺序装车')
  const sample = page.locator('.program-bar button.primary')
  await enterCode(page, cord)
  const incorrect = await waitRun(page, sample)
  expect(incorrect.verdict).not.toBe('PASS')
  await btn(page, '版本历史').click()
  await page.getByLabel('选择历史版本').selectOption({ index: 2 })
  await btn(page, '恢复为新版本').click()
  expect((await waitRun(page, sample)).verdict).toBe('PASS')
  await page.goto(site.base + '#/lesson/binary-answer')
  await btn(page, '我真的会了吗').click()
  await expect(page.locator('.statement h1')).toContainText('展架上的挂绳')
  await submit(page, cord)
  await btn(page, '查看完整解析与参考实现').click()
  await expect(page.locator('.answer')).toContainText('逐步解析')
  await page.close()
  await site.advanceStudyDay()
  const next = await browser.newPage({ viewport: { width: 1366, height: 768 }, locale: 'zh-CN' })
  try {
    await local(next)
    await signIn(next, site)
    await next.goto(site.base + '#/review')
    await expect(next.getByText('复习安排')).toBeVisible()
    await next.goto(site.base + '#/lesson/binary-answer')
    await btn(next, '我真的会了吗').click()
    await expect(next.locator('.statement h1')).toContainText('证书打印室')
    await submit(next, printers)
    await next.goto(site.base + '#/map/binary-answer')
    await expect(next.locator('.skill-inspect .badge').first()).toHaveText('已掌握')
    await shot(next, 'binary-mastery', true)
    await next.goto(site.base + '#/review')
    await next.locator('aside').getByRole('button', { name: '无提示重做' }).first().click()
    await expect(next.locator('.view-lines')).toContainText('sync_with_stdio')
    await expect(next.locator('.view-lines')).not.toContainText('max_element')
    await submit(next, cord)
    await next.goto(site.base + '#/growth')
    await expect(next.locator('.milestone.won')).toHaveCount(2)
    await expect(next.locator('.level-card')).toContainText('30 XP')
    await shot(next, 'recall-growth', true)
    expect(foreign).toEqual([])
  } finally {
    await next.context().close()
  }
})

test('课程症状、短诊断、返回原题、固定和更正建议', async ({ page, site }) => {
  await signIn(page, site)
  await page.goto(site.base + '#/courses')
  for (const keyword of ['二分死循环', '多组数据第二组错', 'long long 还是溢出']) {
    await btn(page, keyword).click()
    await expect(page.locator('.course-row').first()).toBeVisible()
  }
  await page.goto(site.base + '#/work/first-ge')
  await page.locator('.finish-action').click()
  await page.getByLabel('最早的卡点').selectOption('right')
  await btn(page, '保存复盘').click()
  await expect(page.locator('.record-card')).toBeVisible()
  await btn(page, '今天').click()
  await expect(page.locator('.focus-copy')).toContainText('重复元素的右边界')
  await btn(page, '开始学习').click()
  await expect(page.locator('.diagnostic')).toContainText('1, 2, 2, 2, 5')
  await btn(page, '换个讲法').click()
  await expect(page.locator('.diagnostic')).toContainText('排队')
  await page.locator('.diagnostic button').filter({ hasText: '4，下一个数' }).click()
  await expect(page.locator('.diagnostic')).toContainText('回答正确')
  await btn(page, '回原题').click()
  await expect(page.locator('.statement h1')).toContainText('首个到达刻度')
})
