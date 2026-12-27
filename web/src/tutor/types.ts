export type Scope = 'problem' | 'lesson' | 'review' | 'map'
export type Mode = 'full' | 'meaning' | 'hint' | 'debug' | 'rephrase' | 'quiz' | 'term' | 'review'
export const modes: Record<Mode, string> = {
  full: '用我的代码讲题',
  meaning: '只讲题意',
  hint: '只给提示',
  debug: '只查错',
  rephrase: '换个讲法',
  quiz: '反过来考我',
  term: '解释术语',
  review: '一起复盘',
}
export const steps = ['分析我的代码', '最小改动', '正确解法', '如何想到、如何写出来', '推荐下一道题']
export const levels = [
  '未获实质帮助',
  '术语与题意',
  '观察',
  '关键提示',
  '定位错误',
  '伪代码',
  '完整讲解',
  '已采纳修正',
]
export const hints = ['观察什么', '关键性质', '伪代码']

export interface Material {
  kind: 'statement' | 'run' | 'notes' | 'course' | 'selection' | 'skills' | 'manifest'
  label: string
  text: string
  runId?: string
  sourceTurn?: number
  ordinal?: number
}

export interface TeacherProps {
  scope: Scope
  subject: string
  title?: string
  snapshotId?: number
  selection?: string
  materials?: Material[]
  dirty?: boolean
  disabled?: boolean
  onJump?: (file: string, line: number) => void
  onCaseJump?: (label: string) => void
  onProblem?: (id: string) => void
  onLesson?: (id: string) => void
  onPatched?: (id: number) => void
  onCase?: (input: string, expected?: string) => void
  onReview?: () => void
  onDraftFile?: (name: string, content: string) => void
}

export type Forecast = {
  daily_requests: number
  monthly_requests: number
  daily_tokens: number
  monthly_tokens: number
  concurrent: number
  per_minute: number
}
export type Used = Forecast & { estimated: number; failed: number }
export type Quota = { limits: Forecast | null; used: Used; dayReset: string; monthReset: string }
export interface Model {
  id: number
  name: string
  provider: string
  protocol: 'chat' | 'responses'
  default: boolean
  ready: boolean
  stream: boolean
  context: number
  output: number
}
export type ModelConfig = Model & {
  keyRef: string
  baseURL: string
  enabled: boolean
  timeout: number
  streamUsage: boolean
  modernLimit: boolean
  noStore: boolean
  updated: string
}
export type Account = {
  id: number
  username: string
  active: boolean
  enabled: boolean
  models: number[]
  limits: Forecast
  used: Used
}
export type AdminOverview = {
  accounts: Account[]
  models: ModelConfig[]
  site: Forecast
  used: Used
  breakdown: {
    user_id: number
    provider: string
    name: string
    purpose: string
    requests: number
    tokenCount: number
    estimates: number
    failures: number
  }[]
  probe: string
  quality: string
}

export const memoryKinds = {
  preference: '教学偏好',
  goal: '学习目标',
  skill: '技能证据',
  mistake: '重复卡点',
  method: '纠正办法',
  review: '待复习',
}
export type MemoryKind = keyof typeof memoryKinds
export type MemoryState = 'active' | 'paused' | 'improved'
export type Memory = {
  id: number
  kind: MemoryKind
  text: string
  source: string
  skill: string
  evidence: string[]
  pinned: boolean
  state: MemoryState
  expires: string | null
  expired: boolean
  verified: string
  created: string
  updated: string
  successes: string[]
  unverified: boolean
}
export type MemoryList = {
  enabled: boolean
  memories: Memory[]
  lessons: { id: string; title: string }[]
  mistakes: { id: string; cause: string; skills: string[] }[]
}

export interface Thread {
  id: number
  title: string
  scope: Scope
  subject: string
  updated: string
  revision: number
}
export interface Options {
  models: Model[]
  threads: Thread[]
  quota: Quota
  language: string | null
  version: number | null
  files: Record<string, string>
  lesson: { id: string; title: string; version: number; text: string } | null
  skills: string
  memories: Memory[]
  memoryEnabled: boolean
}
export type Review = { cause: string; evidence: string; next: string; problem: string }
export type Advice = {
  id: string
  title: string
  url: string
  reason: string
  difference: string
  difficulty: string
  difficultySource?: string
  source: string
  minutes: number
  external: boolean
}
export interface Patch {
  file: string
  line: number
  old: string
  new: string
  why: string
}
export interface Turn {
  id: number
  mode: Mode
  question: string
  answer: string
  steps: string[]
  status: string
  error: string
  hint: number
  level: number
  labels: { kind: string; label: string; runId?: string; version?: number }[]
  created: string
  model: string
  tokens: number | null
  estimated: boolean
  paths: string[]
  snapshotId: number | null
  version: number | null
  reusable: boolean
  reviewSaved: boolean
  changes: Patch[]
  rejected: number
  undo: number | null
  recommendations: Advice[]
  cases: { input: string; expected: string | null }[]
  draftFiles: { name: string; content: string }[]
  review: Review | null
}
export interface Conversation extends Thread {
  draft: string
  summary: string
  suggestion: string
  turns: Turn[]
  more: boolean
}

export type Selection = {
  language: boolean
  useHistory: boolean
  useSummary: boolean
  useLesson: boolean
  useSkills: boolean
  useCandidates: boolean
  suspendMemory: boolean
  memoryIds: number[]
  files: string[]
  materials: Material[]
}
export interface Question extends Selection {
  thread: number
  model: number
  question: string
  mode: Mode
  hint: number
  snapshotId?: number
}
export interface Preview {
  ticket: string
  mode: Mode
  question: string
  budget: number
  model: Model
  materials: { kind: string; label: string; text: string }[]
  history: { role: 'user' | 'assistant'; content: string }[]
  skipped: number
  instructions: string
}
export type ReplyFrame =
  | { type: 'start'; turn: number }
  | { type: 'delta'; text: string }
  | { type: 'ping' }
  | {
      type: 'done'
      turn: number
      status: string
      error: string
      tokens: number
      estimated: boolean
      level: number
    }
