import type { Material } from '../tutor/types'

export type LangID = 'cpp17' | 'cpp20' | 'python3'
export type Build = 'release' | 'debug' | 'asan' | 'ubsan'
export type Role = 'main' | 'brute' | 'generator' | 'validator' | 'checker' | 'property' | 'interactor'
export type Mode =
  | 'cases'
  | 'course'
  | 'stress'
  | 'compare'
  | 'replay'
  | 'shrink'
  | 'property'
  | 'performance'
  | 'interactive'
  | 'prepare'
  | 'template'
  | 'debugger'
export interface RunTarget {
  id: string
  role: Role
  entry: string
  language: LangID
  sources: string[]
}
export interface TestCase {
  name: string
  input: string
  expected?: string | null
  group?: string
  points?: number
  explanation?: string
}
export interface RunStatus {
  available: boolean
  reason: string
  languages: LangID[]
  environments: Partial<Record<LangID, { version: string; image: string; supports?: string[] }>>
}
export type Comparison = {
  mode: 'strict' | 'lines' | 'tokens' | 'float' | 'checker'
  abs?: number
  rel?: number
}
export interface RunOptions {
  mode: Mode
  target?: string
  build?: Build
  cases?: TestCase[]
  compare?: Comparison
  seed?: number
  rounds?: number
  timeMs?: number
  budget?: number
  format?: 'lines' | 'array' | 'groups' | 'ranges'
  other?: string
  otherSnapshot?: number
  generator?: string
  brute?: string
  validator?: string
  checker?: string
  assertion?: string
  property?: 'custom' | 'sorted' | 'interval' | 'aba'
  interactor?: string
  protocol?: 'function' | 'lines'
  queries?: number
  source?: string
  breakpoints?: { file: string; line: number }[]
}
export interface Laboratory {
  title: string
  instructions: string
  targets: RunTarget[]
  files: Record<string, string>
  cases: TestCase[]
  options: RunOptions
}
export interface RunPanelRef {
  runSamples: () => void
  runCourse: () => void
  jumpCase: (name: string) => void
  showLabs: () => void
  showPrepare: () => void
  showHistory: (id?: string) => void
}
export interface RunPanelProps {
  problemId: string
  snapshotId?: number | null
  files: Record<string, string>
  targets: RunTarget[]
  cases: TestCase[]
  samples: TestCase[]
  course?: boolean
  restricted?: 'contest' | 'independent' | null
  allowDebug?: boolean
  allowRun?: boolean
  allowImport?: boolean
  experiment?: Laboratory | null
  save: () => Promise<number>
  onCasesChange: (cases: TestCase[]) => void
  onJump: (file: string, line: number, column?: number) => void
  onAddFile: (path: string, content: string) => void
  onLab?: (lab: Laboratory, key: string) => void
  onAsk?: (material: Material) => void
  onResult?: (run: RunDetails) => void
  onStatus?: (status: RunStatus) => void
  onLesson?: (id: string) => void
  onPaperPractice?: () => void
  onExpand?: () => void
}
export interface RunSummary {
  id: string
  snapshot: number
  version: number
  mode: Mode
  target: string
  build: Build
  state: 'queued' | 'compiling' | 'running' | 'cancelling' | 'finished' | 'error' | 'cancelled'
  done: number
  total: number
  verdict: string
  message: string
  created: string
}
export interface RunDetails extends RunSummary {
  config: RunOptions
  result: Partial<RunResult>
}
export interface CodeLocation {
  file: string
  line: number
  column: number
  message: string
  function?: string
}
export interface Position {
  line: number
  column: number
  excerpt: string
  character: string
}
export interface Pause {
  ticket: number
  stack: CodeLocation[]
  values: Record<string, string>
  log: string
  stdout: string
}
export interface Capture {
  name?: string
  verdict: string
  stdout: string
  stderr: string
  timeMs?: number | null
  memoryKiB?: number | null
  message?: string
  locations?: CodeLocation[]
  trace?: CodeLocation[]
  other?: Capture
  checker?: Capture
  related?: Capture
  assertion?: Capture
  transcript?: { from: string; text: string; ms: number }[]
  diagnostic?: { verdict: string; transcript: { from: string; text: string; ms: number }[] }
  stops?: Pause[]
  interactor?: Capture
  truncated?: boolean
  diff?: { token?: number; expected: Position; actual: Position }
}
export interface Compilation extends Capture {
  role: string
  id: string
  language: LangID
  version: string
  build: Build
  cacheHit: boolean
}
export interface Counterexample {
  input: string
  seed?: number
  fast: Capture
  slow: Capture
  verdict: string
  validated: boolean
  generatorStderr?: string
}
export interface RunResult {
  pause?: Pause
  compiled: Compilation[]
  elapsedMs: number
  passed: number
  cases: Capture[]
  groups: { name: string; points: number; score: number; passed: boolean; indices: number[] }[]
  role?: string
  tool?: Capture
  seed?: number
  reductions?: number
  counterexample?: Counterexample
}
export interface Regression extends TestCase {
  id: string
  source: string | null
  repaired: string | null
  notes: string
  problem: string
  provenance: { seed?: number; failure?: string }
  archived?: boolean
}
export interface Suite {
  id: string
  name: string
  problem: string
  target: string
  example: RunTarget & { files: Record<string, string> }
  cases: TestCase[]
  latest: string | null
  status: string
  updated: string
  version?: string
  archive?: {
    created: string
    version: number
    verdict: string
    cases: { name: string; verdict: string }[]
  } | null
}
