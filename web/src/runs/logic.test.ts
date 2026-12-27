import { describe, expect, it } from 'vitest'
import { chooseFailed, companion, pairedFiles, publicCase } from './logic'
import type { RunDetails, TestCase } from './types'

describe('工作台自测输入', () => {
  it('只取 Companion 中允许使用的测试数据，空输出和无预期分开', () => {
    const test = companion(
      JSON.stringify({ url: 'https://example.com', tests: [{ input: 'a', output: '' }, { input: 'b' }] }),
    )
    expect(test).toEqual([
      { name: '导入 1', input: 'a', expected: '' },
      { name: '导入 2', input: 'b', expected: null },
    ])
    expect(() => companion('{"tests":[{"input":3}]}')).toThrow()
    expect(() => companion('{}')).toThrow()
  })
  it('优先 .ans，保留同名目录', () => {
    const rows = { 'dir/p.in': '', 'dir/p.ans': '', 'dir/p.out': '', 'p.ans': '' }
    expect(pairedFiles(rows, 'dir/p.in')).toBe('dir/p.ans')
    expect(pairedFiles(rows, 'other/p.in')).toBe('')
  })
  it('一个组失败，整组重测', () => {
    const cases: TestCase[] = ['1', '2', '3', '4'].map((name) => ({ name, input: name }))
    const run = {
      config: { cases },
      result: {
        cases: ['PASS', 'WA', 'NO_EXPECTED', 'PASS'].map((verdict) => ({ verdict })),
        groups: [{ passed: false, indices: [0, 1] }],
      },
    } as RunDetails
    expect(chooseFailed(run).map((c) => c.name)).toEqual(['1', '2'])
  })
  it('加入回归副本时排除原始内部字段', () => {
    const record = { name: '回归', input: '', expected: '', source: 'private' }
    expect(publicCase(record)).toEqual({ name: '回归', input: '', expected: '' })
  })
})
