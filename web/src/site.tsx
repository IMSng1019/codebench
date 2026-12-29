import { createContext, useContext } from 'react'
import { post } from './api'
import { go, work } from './ui'
import type { Activity, Attempt, Catalog, Dashboard, NoteDraft, Task, User } from './types'
import type { CourseView } from './learningPath'
import type { BankView } from './practice'
import { emptyBankView } from './practice'

export const blankCatalog: Catalog = {
  lessons: [],
  goals: {},
  dimensions: {},
  causes: {},
  verdicts: [],
  states: [],
}
export type SiteData = {
  user: User
  courseView: { current: CourseView }
  bankView: { current: BankView | undefined }
  lessonSaves: Set<() => Promise<void>>
  reviewDrafts: Map<number, { version: string; fields: Partial<Attempt> }>
  noteDrafts: Map<string, NoteDraft>
  catalog: Catalog
  dashboard?: Dashboard
  activity: Activity
  dark: boolean
  preferences: (fields: Partial<User>) => Promise<void>
  reload: () => void
  logout: () => void
}
export const Site = createContext<SiteData | null>(null)
export function useSite() {
  return useContext(Site)!
}
export function openPaperPractice(bankView: SiteData['bankView']) {
  bankView.current = { ...emptyBankView, source: 'local', kind: 'quiz' }
  go('bank')
}
export async function flushLessons(saves: SiteData['lessonSaves']) {
  await Promise.all([...saves].map((save) => save()))
}
export function lessonName(catalog: Catalog, id: string) {
  return catalog.lessons.find((n) => n.id === id)?.title || id
}
export function resolveTitle(id: string, catalog: Catalog, dashboard?: Dashboard) {
  return (
    dashboard?.privateNames[id] ||
    dashboard?.problemNames[id] ||
    dashboard?.drafts.find((i) => i.problemId === id)?.title ||
    catalog.lessons.find((l) => l.id === id)?.title ||
    id
  )
}
export async function beginCheck(ref: string) {
  await post('/check', { ref, action: 'begin' })
  window.dispatchEvent(new Event('cb:activity'))
  work(ref)
}
export async function launch(task: Task) {
  if (task.kind === 'check' || task.kind === 'review') return beginCheck(task.ref)
  if (task.kind === 'lesson')
    return go(
      'lesson',
      task.ref,
      task.focus && task.evidence ? task.focus + '~' + task.evidence : task.focus,
    )
  work(task.ref)
}
export async function plan(
  ref: string,
  kind: Task['kind'],
  action: 'pin' | 'defer' | 'remove' | 'unpin' | 'resume',
  days = 1,
) {
  await post('/plan', { ref, kind, action, days })
  window.dispatchEvent(new Event('cb:refresh'))
}
export async function newDraft(title?: string) {
  const row = await post<{ id: string }>('/problems/create', { mode: 'blank', title })
  work(row.id)
}
