import { test, expect, btn, signIn, shot, enterCode, waitRun } from './fixture'

const correct = String.raw`#include <bits/stdc++.h>
using namespace std;

int main() {
    int n, q;
    cin >> n >> q;
    vector<long long> s(n + 1);
    for (int i = 1; i <= n; ++i) {
        int x;
        cin >> x;
        s[i] = s[i - 1] + x;
    }
    while (q--) {
        int l, r;
        cin >> l >> r;
        cout << s[r] - s[l - 1] << '\n';
    }
}
`
const cooling = String.raw`#include <bits/stdc++.h>
using namespace std;
int main() {
    int n, q;
    cin >> n >> q;
    vector<int> t(n + 1), s(n + 1);
    for (int i = 1; i <= n; ++i) {
        cin >> t[i];
        if (i > 1) s[i] = s[i-1] + (t[i] < t[i-1]);
    }
    while (q--) {
        int l, r;
        cin >> l >> r;
        cout << s[r] - s[l] << '\n';
    }
}
`

test.describe('真实隔离节点', () => {
  test.skip(process.env.CB_E2E_RUNNER !== '1', '未启用本机隔离节点验收')
  test('选择时长、前缀和、溢出、独立变式与证据', async ({ page, site }) => {
    test.setTimeout(180000)
    const outgoing: string[] = []
    page.on('request', (r) => {
      if (r.url().startsWith('http') && !r.url().startsWith(site.base)) outgoing.push(r.url())
    })
    await signIn(page, site)
    await shot(page, 'today')
    const time = page.getByRole('group', { name: '可用时间' })
    await btn(time, '15 分钟').click()
    await expect(page.locator('.focus-copy h2')).toContainText('整数')
    await btn(time, '45 分钟').click()
    await expect(page.locator('.focus-copy h2')).toHaveText('前缀和')
    await btn(page, '开始学习').click()
    await page.getByPlaceholder(/写下预测/).fill('7')
    await btn(page, '核对我的思路').click()
    for (let i = 1; i <= 4; i++) await btn(page, '算下一格').click()
    await expect(page.locator('.prefix-demo em')).toContainText('10 − 3 = 7')
    await page.locator('.question button').filter({ hasText: '空和' }).click()
    await btn(page, '检查答案').click()
    await expect(page.locator('.question')).toContainText('回答正确')
    await page.evaluate(() => window.scrollTo(0, 0))
    await shot(page, 'prefix')
    await btn(page, '图书馆的借还记录').click()
    await enterCode(page, correct.replace('long long', 'int'))
    const runSamples = page.locator('.program-bar button.primary')
    const failure = await waitRun(page, runSamples)
    expect(failure.verdict).toBe('WA')
    expect(failure.result.cases.map((c: any) => c.verdict)).toEqual(['PASS', 'WA'])
    await expect(page.locator('.cb-runs')).toContainText('首处差异')
    await shot(page, 'overflow')
    await enterCode(page, correct)
    expect((await waitRun(page, runSamples)).verdict).toBe('PASS')
    const runCourse = btn(page, '站内检测')
    expect((await waitRun(page, runCourse)).verdict).toBe('PASS')
    await shot(page, 'workspace')
    await page.locator('.finish-action').click()
    await expect(page.getByRole('dialog')).toContainText('站内检测通过')
    await page.getByLabel('最早的卡点').selectOption('overflow')
    await page.getByLabel('解释依据').check()
    await page.getByLabel('写出实现').check()
    await page.getByPlaceholder('哪一步保证了正确性？').fill('减去左端点前面的累计值。')
    await btn(page, '保存复盘').click()
    await expect(page.locator('.record-card')).toContainText('图书馆的借还记录')
    await btn(page, '自己再试一道新题').click()
    await expect(page.locator('.statement')).toContainText('观测站的降温次数')
    await expect(page.locator('.read-tabs')).not.toContainText('课程')
    await enterCode(page, cooling)
    expect((await waitRun(page, runCourse)).verdict).toBe('PASS')
    await page.locator('.finish-action').click()
    await page.getByLabel('解释依据').check()
    await btn(page, '交卷并复盘').click()
    await expect(page.locator('.record-card')).toContainText('独立完成')
    await page.goto(site.base + '#/map/prefix')
    await expect(
      page.locator('.skill-inspect .evidence-list .between').filter({ hasText: '解释依据' }),
    ).toContainText('2 次独立完成')
    await shot(page, 'map', true)
    await btn(page, '我的成长').click()
    await expect(page.locator('.level-card')).toContainText('25 XP')
    await shot(page, 'growth', true)
    expect(outgoing).toEqual([])
  })

  test('多程序生成、发现差异、合法缩减、保存回归及修复重放', async ({ page, site }) => {
    test.setTimeout(300000)
    await signIn(page, site)
    await page.goto(site.base + '#/work')
    await btn(page, '创建多程序对拍').click()
    await expect(page.locator('.file-tree')).toContainText('brute.cpp')
    const failure = await waitRun(page, btn(page, '开始自动对拍'))
    expect(failure.result.counterexample.validated).toBe(true)
    await expect(page.locator('.r-body')).toContainText('快解')
    await page.setViewportSize({ width: 1650, height: 1040 })
    const sep = page.getByRole('separator', { name: '测试面板高度' })
    await sep.focus()
    for (let i = 0; i < 6; i++) await sep.press('ArrowUp')
    await shot(page, 'stress')
    const shrunk = await waitRun(page, btn(page, '按原版本缩减'))
    expect(shrunk.result.counterexample.validated).toBe(true)
    await page.getByLabel('我已核对输入与慢解').check()
    await btn(page, '保存回归').click()
    await expect(page.locator('.r-body')).toContainText('已保存回归')
    await enterCode(page, cooling)
    const replay = await waitRun(page, btn(page, '新旧版本重放'))
    expect(replay.verdict).toBe('PASS')
    await shot(page, 'replay')
    await page.goto(site.base + '#/growth')
    await expect(page.locator('.milestone.won')).toContainText('反例猎手')
    await expect(page.locator('.level-card')).toContainText('5 XP')
  })
})
