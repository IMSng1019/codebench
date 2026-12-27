import type { Build, LangID, Mode, Role, RunDetails, RunSummary, TestCase } from './types'

export const languages: Record<LangID, string> = { cpp17: 'GNU++17', cpp20: 'GNU++20', python3: 'Python 3' }
export const builds: Record<Build, string> = {
  release: '竞赛构建',
  debug: '调试与轨迹',
  asan: 'ASan 内存诊断',
  ubsan: 'UBSan 未定义行为',
}
export const roles: Record<Role, string> = {
  main: '主解',
  brute: '慢解',
  generator: '生成器',
  validator: '输入校验器',
  checker: '答案检查器',
  property: '性质断言',
  interactor: '交互器',
}
export const modes: Record<Mode, string> = {
  cases: '用例测试',
  course: '站内检测',
  stress: '自动对拍',
  compare: '双解对照',
  replay: '新旧重放',
  shrink: '缩减反例',
  property: '性质检验',
  performance: '性能测试',
  interactive: '交互模拟',
  prepare: '提交前复测',
  template: '模板验证',
  debugger: '断点与单步',
}
export const states: Record<RunSummary['state'], string> = {
  queued: '正在排队',
  compiling: '正在编译',
  running: '正在运行',
  cancelling: '正在停止',
  cancelled: '已停止',
  error: '服务异常',
  finished: '已结束',
}
export const labels: Record<string, string> = {
  PASS: '通过',
  WA: '结果不同',
  RE: '运行错误',
  CE: '编译错误',
  TLE: '运行超时',
  MLE: '超出内存',
  OLE: '输出超限',
  NO_EXPECTED: '仅运行',
  OK: '正常',
  TOOL_ERROR: '工具异常',
  ERROR: '服务异常',
  CANCELLED: '已停止',
  BUDGET: '用完预算',
  MATCH: '暂未发现差异',
  DIFFERENT: '两份输出不同',
  CHANGED: '未复现',
  PROPERTY_PASS: '性质成立',
  PROPERTY_FAIL: '性质不成立',
  OBSERVED: '对照值',
  QUERY_LIMIT: '超出询问次数',
  PROTOCOL: '协议错误',
  BLOCKED: '等待超时',
  PARTIAL: '行不完整',
  UNFLUSHED: '疑似未刷新',
  unverified: '未验证',
  stale: '需重新验证',
  ...states,
}
export const grade = (v: string) =>
  ['PASS', 'OK', 'PROPERTY_PASS', 'MATCH'].includes(v)
    ? 'ok'
    : [
          'NO_EXPECTED',
          'OBSERVED',
          'CANCELLED',
          'stale',
          'unverified',
          'BUDGET',
          'CHANGED',
          '',
          ...Object.keys(states),
        ].includes(v)
      ? 'neutral'
      : 'fail'
export const pending = (run?: RunSummary | null) =>
  !!run && !['finished', 'cancelled', 'error'].includes(run.state)

export function chooseFailed(run: RunDetails): TestCase[] {
  const cases = run.config.cases ?? [],
    results = run.result.cases ?? []
  const failed = new Set<number>()
  results.forEach((row, index) => {
    if (grade(row.verdict) === 'fail') failed.add(index)
  })
  for (const group of run.result.groups ?? [])
    if (!group.passed) for (const index of group.indices) failed.add(index)
  return cases.filter((_, i) => failed.has(i))
}

export function pairedFiles(rows: Record<string, string>, input: string) {
  const stem = input.replace(/\.in$/i, '')
  const keys = Object.keys(rows)
  for (const ext of ['.ans', '.out']) {
    const match = keys.find((k) => k.toLowerCase() === (stem + ext).toLowerCase())
    if (match) return match
  }
  return ''
}

// Import only the sample pairs, never a URL, command or external account field.
export function companion(value: string): TestCase[] {
  if (value.length > 12 * 1024 * 1024) throw Error('导入内容超过 12 MiB。')
  let data: unknown
  try {
    data = JSON.parse(value)
  } catch {
    throw Error('请粘贴完整的 Competitive Companion JSON。')
  }
  if (
    !data ||
    typeof data !== 'object' ||
    !('tests' in data) ||
    !Array.isArray(data.tests) ||
    data.tests.length < 1 ||
    data.tests.length > 64
  )
    throw Error('需要包含 1 至 64 条用例的 tests 数组。')
  return data.tests.map((x: unknown, i: number) => {
    if (
      !x ||
      typeof x !== 'object' ||
      !('input' in x) ||
      typeof x.input !== 'string' ||
      ('output' in x && x.output !== null && typeof x.output !== 'string')
    )
      throw Error('第 ' + (i + 1) + ' 组的输入或输出格式不正确。')
    return {
      name: '导入 ' + (i + 1),
      input: x.input,
      expected: 'output' in x && typeof x.output === 'string' ? x.output : null,
    }
  })
}

export const message = (reason: unknown) =>
  reason instanceof Error ? reason.message : '操作失败，请重试。'
export const sizeText = (n: number) =>
  n >= 1048576 ? (n / 1048576).toFixed(1) + ' MiB' : (n / 1024).toFixed(1) + ' KiB'
export const caseName = (value: TestCase, i: number) => value.name || '用例 ' + (i + 1)
export function fileDownload(filename: string, body: string) {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob([body], { type: 'text/plain;charset=utf-8' }))
  link.download = filename
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(link.href), 1000)
}
export function publicCase(data: TestCase): TestCase {
  return { name: data.name, input: data.input, expected: data.expected ?? null }
}
