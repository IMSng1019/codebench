import type { Attempt, ProblemMeta, Draft } from './types'

export type BankView = {
  source: 'local' | 'external' | 'private'
  query: string
  skill: string
  platform: string
  kind: string
  progress: string
  tags: boolean
  focus?: string
}

export const emptyBankView: BankView = {
  source: 'external',
  query: '',
  skill: '',
  platform: '',
  kind: '',
  progress: '',
  tags: false,
}

export function draftKind(item: Draft) {
  if (item.contest) return '比赛草稿'
  if (item.kind === 'quiz') return '推演题'
  if (item.slot.startsWith('example-')) return '示例副本'
  if (item.slot.startsWith('copy')) return '修订副本'
  if (item.slot.startsWith('check-')) return '独立检测'
  return '我的草稿'
}

export const practiceLabels = {
  fresh: '未开始',
  exposed: '看过讲解',
  unfinished: '待继续',
  independent: '独立完成',
  assisted: '提示后完成',
}

export function practiceProgress(record: Pick<Attempt, 'status' | 'verified'> | undefined, seen: boolean) {
  if (!record) return seen ? 'exposed' : 'fresh'
  if (record.verified && (record.status === 'independent' || record.status === 'assisted'))
    return record.status
  return 'unfinished'
}

function matches(query: string, fields: string[]) {
  const text = fields.join(' ').toLowerCase()
  return query
    .trim()
    .toLowerCase()
    .split(/\s+/)
    .every((word) => text.includes(word))
}

export function matchesProblem(
  item: Pick<ProblemMeta, 'id' | 'title' | 'skills' | 'platform'>,
  query: string,
  title: (key: string) => string,
) {
  const aliases =
    item.platform === 'cf' ? ['CF' + item.id, 'CF' + item.id.replace('/', ''), 'Codeforces'] : []
  return matches(query, [item.id, item.title, ...aliases, ...item.skills.map(title)])
}

export function reviewMatches(
  record: Pick<Attempt, 'ref' | 'method' | 'reflection' | 'external' | 'groups'>,
  title: string,
  cause: string,
  query: string,
) {
  return matches(query, [
    record.ref,
    title,
    cause,
    record.method,
    record.reflection,
    record.external,
    ...record.groups,
  ])
}
