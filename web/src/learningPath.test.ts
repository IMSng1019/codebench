import { describe, expect, test } from 'vitest'
import { adjacentLessons, filterLessons } from './learningPath'
import type { Skill } from './types'

const course = (id: string, chapter: string, title: string) =>
  ({
    id,
    chapter,
    title,
    scope: '例子',
    keywords: ['long long'],
    guided: 'guided-' + id,
    variants: [],
    prerequisites: [],
  }) as unknown as Skill
const lessons = [
  course('a', '基础', '起点'),
  course('x', '实战', '推理'),
  course('b', '基础', '二分'),
  course('c', '基础', '收尾'),
]
const done = (id: string) => id === 'b'
describe('按目录自由往返', () => {
  test('沿章节顺序移动，只有完成并继续跳过已完成课', () => {
    const path = adjacentLessons(lessons, 'a', done)
    expect(path.previous).toBeUndefined()
    expect(path.next?.id).toBe('b')
    expect(path.unfinished?.id).toBe('c')
    expect(adjacentLessons(lessons, 'c', done).next?.id).toBe('x')
    expect(adjacentLessons(lessons, 'x', done).previous?.id).toBe('c')
    expect(adjacentLessons(lessons, 'x', done).unfinished).toBeUndefined()
    expect(adjacentLessons(lessons, 'bad', done).next).toBeUndefined()
  })
  test('只在当前筛选范围内批量标记，支持多词检索与题名', () => {
    const choose = (q: string, chapter: string, filter: 'all' | 'done' | 'unfinished') =>
      filterLessons(lessons, { q, chapter, filter }, done, { 'guided-b': '图书馆的借还记录' })
    expect(choose('二分 LONG long', '基础', 'all').map((v) => v.id)).toEqual(['b'])
    expect(choose('图书馆', '', 'done').map((v) => v.id)).toEqual(['b'])
    expect(choose('', '基础', 'unfinished').map((v) => v.id)).toEqual(['a', 'c'])
    expect(choose('', '实战', 'done')).toEqual([])
    expect(lessons.map((l) => l.id)).toEqual(['a', 'x', 'b', 'c'])
  })
})
