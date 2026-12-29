import { expect, test } from 'vitest'
import { matchesProblem, practiceProgress, reviewMatches } from './practice'

const cf = { id: '474/B', title: 'Worms', skills: ['prefix'], platform: 'cf' }
test('搜原题支持完整后缀、中文知识点和多个关键词', () => {
  for (const q of ['CF 474B', 'cf474/b', '474/B', 'worm 前缀'])
    expect(matchesProblem(cf, q, () => '前缀和')).toBe(true)
  expect(matchesProblem({ ...cf, id: '474/B1' }, 'CF 474B1', () => '')).toBe(true)
  expect(matchesProblem(cf, 'CF 474B1', () => '')).toBe(false)
  expect(matchesProblem({ ...cf, platform: 'luogu' }, 'CF474B', () => '')).toBe(false)
})
test('讲解和未交卷的检测不算独立成绩，已完成后开新草稿不抹掉成绩', () => {
  expect(practiceProgress(undefined, false)).toBe('fresh')
  expect(practiceProgress(undefined, true)).toBe('exposed')
  expect(practiceProgress({ status: 'open', verified: true }, true)).toBe('unfinished')
  expect(practiceProgress({ status: 'paused', verified: false }, true)).toBe('unfinished')
  expect(practiceProgress({ status: 'independent', verified: false }, true)).toBe('unfinished')
  expect(practiceProgress({ status: 'independent', verified: true }, true)).toBe('independent')
  expect(practiceProgress({ status: 'assisted', verified: true }, true)).toBe('assisted')
})
test('复盘能用错因、笔记、题号组合检索，匹配大小写和空格', () => {
  const row = {
    ref: '474/B',
    method: '先用 long long 存和',
    reflection: '先看边界',
    external: '',
    groups: [],
  }
  expect(reviewMatches(row, 'Worms', '读题偏差', 'worm  读题 LONG')).toBe(true)
  expect(reviewMatches(row, 'Worms', '读题偏差', '474/B 边界')).toBe(true)
  expect(reviewMatches(row, 'Worms', '读题偏差', '二分')).toBe(false)
})
