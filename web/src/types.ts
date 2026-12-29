import type { LangID, Laboratory, RunTarget, TestCase } from './runs/types'

export type Prefs = {
  split?: number
  panel?: number
  teacher?: number
  font?: number
  indent?: number
  swapped?: boolean
  reduceMotion?: boolean
  levelNotices?: boolean
  wrap?: boolean
  showTree?: boolean
  lineNumbers?: boolean
  theme?: 'system' | 'light' | 'dark'
  lastTabs?: number[]
}
export interface User {
  id: number
  username: string
  staff: boolean
  minutes: number
  goal: string
  focus: string
  language: LangID
  prefs: Prefs
  intervals: number[]
  lastRef: string
  lastKind: string
}
export type Quiz = { question: string; options: string[] }
export type Skill = {
  id: string
  title: string
  chapter: string
  skills: string[]
  version: number
  minutes: number
  prerequisites: string[]
  source: string
  scope: string
  intro: string
  keywords: string[]
  guided: string
  guidedKind: 'code' | 'quiz'
  guidedMinutes: number
  variants: string[]
  tools: string[]
  reading: { title: string; url: string }[]
}
export interface Catalog {
  lessons: Skill[]
  goals: Record<string, string>
  dimensions: Record<string, string>
  causes: Record<string, string>
  verdicts: string[]
  states: string[]
}
export type LessonSection = 'start' | 'demo' | 'steps' | 'trace' | 'proof' | 'quiz'
export type PrefixState = { left: number; right: number; pos: number }
export type BinaryState = { target: number; last: boolean; pos: number }
export type LessonDraft = {
  step?: number
  prediction?: string
  demo?: PrefixState | BinaryState
  section?: LessonSection
}
export type Lesson = Skill & {
  recall: string
  prediction: string
  predictionAnswer: string
  steps: string[]
  proof: string
  complexity: string
  pitfall: string
  trace: { columns: string[]; rows: string[][] }
  quiz: Quiz
  offline: string
  guidedTitle: string
  hasCode: boolean
  completed: boolean
  progress: LessonDraft
  progressRevision: number
}
export type ProblemMeta = {
  id: string
  title: string
  platform: string
  status: string
  url: string
  skills: string[]
  revision?: number
  minutes?: number
  kind?: 'quiz' | 'code'
  independent?: boolean
  lesson?: string
  difficulty?: string
  difficultySource?: string
  reason?: string
}
export type Statement = {
  statement: string
  input: string
  output: string
  constraints: string
  samples: TestCase[]
}
export type Problem = ProblemMeta &
  Statement & {
    quiz?: Quiz
    prerequisites?: string[]
    version?: number
  }
export type Bank = { local: ProblemMeta[]; external: ProblemMeta[]; private: ProblemMeta[] }
export type View = {
  active?: string
  tabs?: string[]
  positions?: Record<string, { line: number; column: number; scroll: number; left: number }>
}
export type Project = {
  files: Record<string, string>
  folders: string[]
  targets: RunTarget[]
  cases: TestCase[]
}
export type Snapshot = Project & {
  id: number
  version: number
  workspace: number
  problemId: string
  slot: string
  language: LangID
  created: string
  reason: string
  contest: number | null
  attempt: number | null
  view: View
}
export type ProjectState = {
  snapshot: Snapshot
  problem: Problem
  independent: boolean
  quizResponse?: { selected: number; correct: boolean; explanation: string } | null
  contest: number | null
  help: number
  rules: Rules
  verified: boolean
  experiment: Laboratory | null
}
export type Draft = Pick<
  Snapshot,
  'workspace' | 'version' | 'language' | 'problemId' | 'slot' | 'contest'
> & { title: string; updated: string; kind: 'code' | 'quiz' }
export type Attempt = {
  id: number
  ref: string
  status: string
  mode: string
  verified: boolean
  date: string
  skills: string[]
  dimensions: string[]
  help: number
  cause: string
  rating: string
  created: string
  finished: string | null
  verifiedBy: string
  reviewVersion: string
  method: string
  elapsed: number
  breaks: number
  reflection: string
  external: string
  groups: string[]
  revisited: boolean
  helpLog: { source: string; level: number; at: string }[]
  version: number
}
export type Task = {
  kind: 'check' | 'review' | 'lesson' | 'resume' | 'problem'
  ref: string
  title: string
  reason: string
  minutes: number
  skill: string
  evidence: number | null
  condition: string
  change: string
  focus: string
}
export type Progress = {
  status: string
  manual: boolean
  checked: boolean
  lessonDone: boolean
  marked: boolean
  markVersion: number
  mastered: boolean
  due: boolean
  independent: number
  assisted: number
  explain: boolean
  delayed: boolean
  transfer: boolean
  evidence: number[]
  dimensions: Record<string, number>
  gap: string
}
export type GrowthRules = { version: number; items: { id: string; label: string; points: number }[] }
export type Growth = {
  rules: GrowthRules
  xp: number
  level: number
  perLevel: number
  topics: string[]
  events: {
    id: number
    rule: string
    run?: string
    reason: string
    points: number
    ref: string
    date: string
    attempt: number | null
    version: number
  }[]
  badges: {
    name: string
    condition: string
    earned: boolean
    ref?: string
    run?: string
    attempts: number[]
  }[]
  week: { first: number[]; assisted: number[]; recall: number[] }
}
export type Dashboard = {
  lastRef: string
  lastKind: string
  tasks: Task[]
  skills: Record<string, Progress>
  growth: Growth
  goalIds: string[]
  goalComplete: boolean
  verifiedGoal: boolean
  nextGoal: string
  records: Attempt[]
  reviews: {
    ref: string
    attempt: number
    date: string
    due: string
    stage: number
    assisted: boolean
    skill: string
    ready: boolean
  }[]
  plan: {
    id: number
    kind: string
    intent: Task['kind']
    ref: string
    pinned: boolean
    until: string | null
    reason: string
  }[]
  drafts: Draft[]
  challenge: { id: string; minutes: number }[]
  today: string
  seen: string[]
  privateNames: Record<string, string>
  problemNames: Record<string, string>
}
export type Rules = {
  selfTest: boolean
  debug: boolean
  templates: boolean
  import: boolean
  external: boolean
  penalty: number
  counted: string[]
}
export interface Race {
  id: number
  name: string
  focus: string
  problems: string[]
  mode: 'formal' | 'closed' | 'mock'
  rules: Rules
  ends: string
}
export type Activity = { user: number; exam: string | null; contest: Race | null; server: string }
export type Contest = Race & {
  created: string
  finished: string | null
  minutes: number
  elapsed: number
  server: string
  names: Record<string, string>
  review: string
  board: Record<string, Record<string, string | string[] | boolean[]>>
  events: { id: number; kind: string; ref: string; minute: number; detail: string; created: string }[]
  score: {
    solved: number
    penalty: number
    last: number | null
    rows: { ref: string; solved: boolean; misses: number; minute: number | null; penalty: number }[]
  }
}
export type NoteDraft = Partial<Note> & Pick<Note, 'title' | 'body' | 'category'>
export type Note = {
  id: number
  category: string
  title: string
  body: string
  lesson: string
  ref: string
  snapshot: number | null
  template: number | null
  language: LangID | ''
  updated: string
  version: number
}
