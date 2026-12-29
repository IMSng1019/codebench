import type { Skill } from './types'

export type CourseFilter = 'all' | 'done' | 'unfinished' | 'bookmarks'
export type CourseView = { q: string; chapter: string; filter: CourseFilter; anchor?: string }

export function filterLessons(
  lessons: Skill[],
  { q, chapter, filter }: CourseView,
  done: (id: string) => boolean,
  titles: Record<string, string>,
  bookmarks?: ReadonlySet<string>,
) {
  const words = q.trim().toLowerCase().split(/\s+/)
  return lessons.filter((item) => {
    if (chapter && item.chapter !== chapter) return false
    if (filter === 'bookmarks' && !bookmarks?.has(item.id)) return false
    if ((filter === 'done' || filter === 'unfinished') && done(item.id) !== (filter === 'done'))
      return false
    const exercises = [item.guided, ...item.variants]
    const text = [
      item.title,
      item.intro,
      item.scope,
      item.id,
      ...item.keywords,
      item.chapter,
      ...exercises,
      ...exercises.map((k) => titles[k]),
    ]
      .join(' ')
      .toLowerCase()
      .replace(/\s/g, '')
    return words.every((word) => text.includes(word))
  })
}

// Content is authored by topic. Chapter boundaries in the reading order match the visible catalog.
export function adjacentLessons(lessons: Skill[], id: string, done: (id: string) => boolean) {
  const chapters = [...new Set(lessons.map((item) => item.chapter))]
  const order = chapters.flatMap((c) => lessons.filter((l) => l.chapter === c))
  const index = order.findIndex((l) => l.id === id)
  return {
    previous: order[index - 1],
    next: index < 0 ? undefined : order[index + 1],
    unfinished: index < 0 ? undefined : order.slice(index + 1).find((l) => !done(l.id)),
  }
}
