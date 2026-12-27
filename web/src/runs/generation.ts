import type { TestCase } from './types'

export const shapes = {
  array: '数组 · n 和 n 个数',
  groups: '多测数组 · T 与各组数组',
  ranges: '区间查询 · n q、温度、闭区间',
  library: '借还记录 · 每项 −10⁹、闭区间',
  tree: '无向树 · n 和 n−1 条边',
}
export const distributions = {
  random: '均匀小整数',
  duplicate: '高重复',
  edges: '极值交替',
  increasing: '正序 / 长链',
  decreasing: '逆序 / 星形',
  forced: '刻意构造重复边界',
}
export interface Generation {
  shape: keyof typeof shapes
  distribution: keyof typeof distributions
  seed: number
  size: number
  levels: number
  queries?: number
}

// Literal input presets only. User-authored generators always run on the node.
export function generate({
  shape,
  distribution,
  seed,
  size,
  levels,
  queries: requested,
}: Generation): TestCase[] {
  if (!Number.isInteger(seed) || seed < 0 || seed > 2147483647)
    throw Error('种子应为 0 到 2147483647 之间的整数。')
  if (!Number.isInteger(levels) || levels < 1 || levels > 8) throw Error('可生成 1 至 8 档。')
  if (!Number.isInteger(size) || size < 1 || size * 2 ** (levels - 1) > 200000)
    throw Error('每组规模须在 1 至 200000 之间。')
  if (requested !== undefined && (!Number.isInteger(requested) || requested < 1 || requested > 200000))
    throw Error('查询数须在 1 至 200000 之间。')
  let state = seed
  const random = (n: number) => {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0
    return Math.floor((state / 4294967296) * n)
  }
  const values = (n: number) =>
    Array.from({ length: n }, (_, i) => {
      switch (distribution) {
        case 'duplicate':
          return random(3) - 1
        case 'edges':
          return i % 2 === 0 ? -100 : 100
        case 'increasing':
          return Math.floor((i * 201) / n) - 100
        case 'decreasing':
          return 100 - Math.floor((i * 201) / n)
        case 'forced':
          return i === 0 ? 3 : i === n - 1 ? -3 : 0
        default:
          return random(201) - 100
      }
    }).join(' ')
  const rows: TestCase[] = []
  let total = 0
  for (let level = 0; level < levels; level++) {
    const n = size * 2 ** level
    let input = ''
    if (shape === 'array') input = n + '\n' + values(n) + '\n'
    if (shape === 'library') {
      const q = requested ?? n
      const left = Math.max(1, Math.floor(n / 2))
      const expected = (String(-1_000_000_000 * (n - left + 1)) + '\n').repeat(q)
      input =
        n + ' ' + q + '\n' + '-1000000000 '.repeat(n).trimEnd() + '\n' + (left + ' ' + n + '\n').repeat(q)
      total += expected.length
      rows.push({ name: '借还 n=' + n + ' q=' + q, input, expected })
    }
    if (shape === 'ranges') {
      const q = requested ?? Math.min(n + 3, 5000)
      const queries = ['1 1', '1 ' + n, n + ' ' + n].slice(0, q)
      while (queries.length < q) {
        const x = random(n) + 1,
          y = random(n) + 1
        queries.push(Math.min(x, y) + ' ' + Math.max(x, y))
      }
      input = n + ' ' + q + '\n' + values(n) + '\n' + queries.join('\n') + '\n'
    }
    if (shape === 'groups') {
      const a = values(n),
        b = values(1)
      input = '3\n' + n + '\n' + a + '\n1\n' + b + '\n' + n + '\n' + a + '\n'
    }
    if (shape === 'tree') {
      const edges: string[] = []
      const ids = Array.from({ length: n }, (_, i) => i + 1)
      for (let i = n - 1; i > 0; i--) {
        const j = random(i + 1)
        ;[ids[i], ids[j]] = [ids[j], ids[i]]
      }
      for (let i = 1; i < n; i++) {
        const parent =
          distribution === 'increasing'
            ? i - 1
            : distribution === 'decreasing'
              ? 0
              : distribution === 'forced'
                ? Math.floor((i - 1) / 2)
                : random(i)
        edges.push(ids[i] + ' ' + ids[parent])
      }
      input = n + '\n' + (edges.length ? edges.join('\n') + '\n' : '')
    }
    if (input.length > 6 * 1024 * 1024) throw Error('单组输入超过 6 MiB，请降低规模。')
    total += input.length
    if (total > 12 * 1024 * 1024) throw Error('输入总量超过 12 MiB，请减少档数。')
    if (shape !== 'library')
      rows.push({
        name: 'n=' + n + ' · ' + shape + ' · ' + distribution + ' · ' + seed,
        input,
        expected: null,
      })
  }
  return rows
}
