import { expect, it } from 'vitest'
import { generate } from './generation'

it('同种子、同参数输出完全一致，翻倍规模的树保持连通和 n−1 条边', () => {
  const opts = { shape: 'tree', distribution: 'random', seed: 217, size: 5, levels: 4 } as const
  const rows = generate(opts)
  expect(generate(opts)).toEqual(rows)
  rows.forEach(({ input }, level) => {
    const [n, ...edges] = input.trim().split(/\s+/).map(Number)
    expect(n).toBe(opts.size * 2 ** level)
    expect(edges.length).toBe(2 * (n - 1))
    const seen = new Set<number>([1])
    for (let round = 0; round < n; round++)
      for (let i = 0; i < edges.length; i += 2) {
        const a = edges[i],
          b = edges[i + 1]
        if (seen.has(a) || seen.has(b)) {
          seen.add(a)
          seen.add(b)
        }
      }
    expect(seen.size).toBe(n)
  })
})
it('区间数据始终有单日和贴边查询', () => {
  const [{ input }] = generate({ shape: 'ranges', distribution: 'edges', size: 10, levels: 1, seed: 0 })
  expect(input).toContain('\n1 1\n1 10\n10 10\n')
})
it('借还记录支持二十万规模并生成可直接核对的极限答案', () => {
  const [row] = generate({ shape: 'library', distribution: 'edges', seed: 1, size: 200000, levels: 1 })
  expect(row.input.length).toBe(5_200_014)
  expect(row.expected?.length).toBe(3_400_000)
  expect(row.expected?.startsWith('-100001000000000\n')).toBe(true)
})
