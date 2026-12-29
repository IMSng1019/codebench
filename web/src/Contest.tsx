import { useCallback, useEffect, useRef, useState } from 'react'
import {
  ArrowRight,
  ArrowUp,
  Check,
  CheckCircle2,
  ClipboardCheck,
  Clock3,
  FileText,
  Flag,
  History,
  ListChecks,
  ListOrdered,
  Pause,
  PenLine,
  Play,
  Printer,
  RefreshCcw,
  RotateCcw,
  Trophy,
  X,
} from 'lucide-react'
import { api, ApiError, getActor, post } from './api'
import {
  Badge,
  Banner,
  CopyButton,
  dateTime,
  Empty,
  fail,
  flash,
  go,
  Heading,
  Load,
  msg,
  period,
  Query,
  study,
  Toggle,
  useData,
  work,
} from './ui'
import { useSite } from './site'
import { labels as runLabels, languages } from './runs/logic'
import type { Bank, Contest, ProblemMeta, Rules } from './types'
import './contest.css'

type Board = Contest['board'][string]
type Draft = { workspace: number; snapshot: number; version: number; language: string; saved: string }
type EventItem = Contest['events'][number]
type Detail = Contest & {
  waiting: string[]
  paused: boolean
  focusSeconds: Record<string, number>
  elapsedSeconds: number
  restSeconds: number
  expired: boolean
  boardVersions: Record<string, string>
  reviewVersion: string
  drafts: Record<string, Draft[]>
  lateSaved?: boolean
}
type Listing = { active: Detail | null; history: Contest[]; verdicts: string[] }
type Material = {
  title: string
  type: string
  language: string
  ref: string
  version: string
  status: string
  sources: string[]
}
const modes = { closed: '单机模拟', mock: '自定规则模拟', formal: '正式比赛' }
const events: Record<string, string> = {
  focus: '切题',
  read: '读题',
  queue: '上机',
  handoff: '交接',
  check: '核对',
  verdict: '手记结果',
  note: '备注',
  break: '离机思考',
  end: '结束',
  enqueue: '加入队列',
  dequeue: '移出队列',
  promote: '调整顺序',
  correction: '更正手记',
  voided: '已撤回',
}
const boardFields: Record<string, string> = {
  reader: '读题人',
  implementer: '实现者',
  reviewer: '检查者',
  queue: '上机备注',
  estimate: '预计机时（分钟）',
  confirmed: '已经确定',
  risk: '最大风险',
  todo: '上机前还差什么',
  hypothesis: '当前猜想',
  counterexample: '最小失败输入',
  excluded: '已排除原因',
  next: '下一步准备查什么',
  switchReason: '换题理由',
  inputs: '输入对象与组数',
  outputs: '输出的精确定义',
  bounds: '边界、单位和规模',
  brute: '最小规模暴力',
  bottleneck: '重复计算与瓶颈',
  reviewGap: '补题分组',
  reviewCause: '最早的卡点',
  reviewEvidence: '可复现证据',
  reviewAction: '下次的检查动作',
  readChecks: '读题检查',
  checklist: '提交检查',
}
const checks = [
  '核对题号、语言标准和主程序版本',
  '在干净环境重编最终文件',
  '回放样例、边界、大数与历史反例',
  '清除日志、重定向、测试程序和私有材料',
  '检查精度、格式、无解与交互刷新',
  '在原站自行提交，核对回执并记录版本',
]
const readChecks = [
  '读清多组数据和总量上限',
  '核对端点、等号、单位和无解标记',
  '独立手算一个小样例',
  '估算最坏时间、内存和整数范围',
]
const preparation = [
  '确认本场允许的设备、资料、工具和语言标准',
  '试机核对键盘、编译、文件保存、评测反馈和澄清入口',
  '约定扫题方向、上机顺序及卡题交接时机',
]
const grades = ['AC', 'WA', 'TLE', 'RE', 'CE', 'MLE', 'OLE']
const language: Record<string, string> = languages
const letter = (i: number) => String.fromCharCode(65 + i)
const letterFor = (race: Detail, ref: string) => letter(race.problems.indexOf(ref))
const clock = (seconds: number) => period(seconds).replace(/^00:/, '')
const activeChanged = () => window.dispatchEvent(new Event('cb:activity'))
const freshRules = (mode: Contest['mode']): Rules => ({
  selfTest: mode !== 'formal',
  templates: false,
  import: false,
  debug: false,
  external: false,
  penalty: 20,
  counted: ['WA', 'RE', 'MLE', 'TLE', 'OLE'],
})
const limits = [
  ['templates', '模板'],
  ['debug', '调试'],
  ['import', '文件导入'],
  ['external', '原题链接'],
] as const

function Paper({
  name,
  minutes,
  rules,
  problems,
  names,
  board = {},
  index = [],
  waiting = [],
}: {
  name: string
  minutes: number
  rules: Rules
  problems: string[]
  names: Record<string, string>
  board?: Record<string, Board>
  index?: Material[]
  waiting?: string[]
}) {
  const rows = problems.length ? problems : ['', '', '']
  return (
    <section className="race-paper">
      <h1>{name || '个人限时训练'} · 纸面分工表</h1>
      <p>
        {minutes} 分钟 · 每次计罚 {rules.penalty} 分钟 · 计罚结果 {rules.counted.join(' / ') || '无'} ·
        自测不计罚时
      </p>
      <p>请先核对当场规则与资料限制。此表供训练使用。</p>
      <h2>试机与约定</h2>
      {preparation.map((text) => (
        <p key={text}>□ {text}</p>
      ))}
      <h2>读题与分工</h2>
      <table>
        <thead>
          <tr>
            <th>题目</th>
            <th>读题 / 实现 / 检查</th>
            <th>已经确定</th>
            <th>最大风险</th>
            <th>上机前还差什么</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((ref, i) => {
            const item = board[ref] || {}
            return (
              <tr key={i}>
                <td>
                  {letter(i)} {names[ref]}
                </td>
                <td>
                  {['reader', 'implementer', 'reviewer'].map((key) => item[key] || '___').join(' / ')}
                </td>
                <td>{item.confirmed}</td>
                <td>{item.risk}</td>
                <td>{item.todo}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
      <h2>上机队列</h2>
      <table>
        <thead>
          <tr>
            <th>次序</th>
            <th>题目</th>
            <th>负责人</th>
            <th>预计分钟</th>
            <th>交接与止损条件</th>
          </tr>
        </thead>
        <tbody>
          {[...waiting, '', '', ''].map((ref, i) => (
            <tr key={i}>
              <td>{i + 1}</td>
              <td>{names[ref]}</td>
              <td>{board[ref]?.implementer}</td>
              <td>{board[ref]?.estimate}</td>
              <td>{board[ref]?.switchReason}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <h2>读题检查</h2>
      {readChecks.map((text) => (
        <p key={text}>□ {text}</p>
      ))}
      <h2>提交前最后一分钟</h2>
      {checks.map((text) => (
        <p key={text}>□ {text}</p>
      ))}
      {index.length > 0 && (
        <>
          <h2>资料索引</h2>
          <p>仅列标题和验证信息。核对适用前提、下标、边界和复杂度。</p>
          <table>
            <thead>
              <tr>
                <th>名称</th>
                <th>关联题或章节</th>
                <th>语言及版本</th>
                <th>依赖与验证情况</th>
              </tr>
            </thead>
            <tbody>
              {index.map((row, i) => (
                <tr key={i}>
                  <td>□ {row.title}</td>
                  <td>{row.ref}</td>
                  <td>
                    {language[row.language] || row.language} {row.version}
                  </td>
                  <td>
                    {row.sources.join('、')} {runLabels[row.status] || row.status || '手工复核'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
      {problems.map((ref, i) => {
        const entry = board[ref] || {}
        if (!Object.values(entry).some(Boolean)) return null
        return (
          <section key={ref} className="race-paper-detail">
            <h2>
              {letter(i)} · {names[ref]}
            </h2>
            {Object.entries(entry).map(
              ([key, value]) =>
                typeof value === 'string' &&
                value && (
                  <p key={key}>
                    <strong>
                      {key.startsWith('late:')
                        ? '赛后补记 · ' + boardFields[key.slice(5)]
                        : boardFields[key]}
                      　
                    </strong>
                    {value}
                  </p>
                ),
            )}
            {checks.map((text, j) => (
              <p key={j}>
                {entry.checklist?.[j] ? '☑' : '□'} {text}
              </p>
            ))}
          </section>
        )
      })}
    </section>
  )
}

function PickProblems({
  items,
  selected,
  change,
}: {
  items: ProblemMeta[]
  selected: string[]
  change: (v: string[]) => void
}) {
  const [query, setQuery] = useState('')
  return (
    <section className="stack">
      <div className="between wrap">
        <strong>题目与顺序 · {selected.length} / 26</strong>
        <Query value={query} onChange={setQuery} placeholder="搜索题目或编号" />
      </div>
      {!!selected.length && (
        <div className="row wrap">
          {selected.map((id, i) => (
            <button
              key={id}
              className="small selected race-chip"
              onClick={() => change(selected.filter((k) => k !== id))}
            >
              {letter(i)} · {items.find((t) => t.id === id)?.title} <X />
            </button>
          ))}
        </div>
      )}
      <div className="problem-picker">
        {items
          .filter((t) => [t.title, t.id].join(' ').toLowerCase().includes(query.toLowerCase()))
          .map((t) => (
            <button
              key={t.id}
              aria-pressed={selected.includes(t.id)}
              onClick={() =>
                change(selected.includes(t.id) ? selected.filter((k) => k !== t.id) : [...selected, t.id])
              }
              disabled={selected.length >= 26 && !selected.includes(t.id)}
            >
              <span>{t.title}</span>
              {t.platform !== 'local' && <small>{t.id}</small>}
              {selected.includes(t.id) && <Check />}
            </button>
          ))}
      </div>
    </section>
  )
}

function Create({ list }: { list: Listing }) {
  const { data, error } = useData<Bank>('/problems')
  const { data: sheet, error: sheetError } = useData<{ items: Material[] }>('/contests?sheet=1')
  const [mode, change] = useState<Contest['mode']>('closed')
  const [name, set] = useState('个人限时训练')
  const [minutes, time] = useState(90)
  const [rules, adjust] = useState<Rules>(freshRules('closed'))
  const [selected, pick] = useState<string[]>([])
  const [index, include] = useState(false)
  const [busy, lock] = useState(false)
  const start = async (retry?: number) => {
    if (busy) return
    lock(true)
    try {
      const row = await post<Detail>(
        '/contests/start',
        retry ? { retry } : { mode, name, minutes, rules, problems: selected },
      )
      activeChanged()
      go('contest', row.id)
    } catch (e) {
      fail(e)
    } finally {
      lock(false)
    }
  }
  if (!data) return <Load error={error} />
  const bank = [
    ...data.local.filter((p) => p.kind === 'code'),
    ...data.private.filter((p) => p.platform !== 'lab'),
    ...data.external.filter((p) => !data.private.some((t) => t.id === p.id)),
  ]
  const names = Object.fromEntries(bank.map((item) => [item.id, item.title]))
  const links = bank.filter(
    (item) =>
      selected.includes(item.id) &&
      item.platform !== 'local' &&
      !item.revision &&
      item.platform !== 'blank',
  )
  const allow =
    Number.isInteger(minutes) &&
    minutes >= 1 &&
    minutes <= 1440 &&
    Number.isInteger(rules.penalty) &&
    rules.penalty >= 0 &&
    rules.penalty <= 180
  return (
    <>
      <div className="race-screen">
        <Heading title="限时训练" sub="给一组题分配机时，练习读题、换题和最后检查。">
          <button onClick={() => study('icpc-1')}>
            <Trophy />
            第一次打 ICPC
          </button>
        </Heading>
        <div className="split-page">
          <div className="card stack race-create">
            <div className="segments">
              {Object.entries(modes).map(([value, label]) => (
                <button
                  key={value}
                  className={value === mode ? 'active' : ''}
                  aria-pressed={value === mode}
                  onClick={() => {
                    change(value as Contest['mode'])
                    adjust(freshRules(value as Contest['mode']))
                  }}
                >
                  {label}
                </button>
              ))}
            </div>
            <div className="form-grid">
              <label>
                比赛名
                <input value={name} maxLength={120} onChange={(e) => set(e.target.value)} />
              </label>
              <label>
                比赛时长（分钟）
                <input
                  type="number"
                  value={minutes || ''}
                  min="1"
                  max="1440"
                  onChange={(e) => time(+e.target.value)}
                />
              </label>
            </div>
            <Banner>
              {mode === 'formal'
                ? '正式比赛停用 AI，旧稿与讲解不可用。请先确认本场允许使用本站，再按规则选择工具。'
                : mode === 'closed'
                  ? '单机模拟会关闭 AI、外部资料、模板、文件导入与调试。比赛计时不因离机而暂停。'
                  : '模拟期间隐藏 AI、知识点、历史解法和提示。其他工具按本场设置开放。'}
            </Banner>
            <div className="row wrap">
              <Toggle
                label="允许站内自测"
                value={rules.selfTest}
                onChange={(v) => adjust({ ...rules, selfTest: v, debug: v && rules.debug })}
              />
              {limits.map(([key, title]) => (
                <Toggle
                  key={key}
                  label={title}
                  disabled={mode === 'closed' || (key === 'debug' && !rules.selfTest)}
                  value={rules[key]}
                  onChange={(v) => adjust({ ...rules, [key]: v })}
                />
              ))}
            </div>
            <details className="race-rules">
              <summary>计分规则 · 每次错误加 {rules.penalty} 分钟</summary>
              <div className="stack">
                <label>
                  每次计罚分钟数
                  <input
                    value={rules.penalty}
                    type="number"
                    min="0"
                    max="180"
                    onChange={(e) => adjust({ ...rules, penalty: +e.target.value })}
                  />
                </label>
                <div className="row wrap">
                  {list.verdicts
                    .filter((v) => v !== 'AC')
                    .map((v) => (
                      <Toggle
                        key={v}
                        label={v}
                        value={rules.counted.includes(v)}
                        onChange={(on) =>
                          adjust({
                            ...rules,
                            counted: on ? [...rules.counted, v] : rules.counted.filter((k) => k !== v),
                          })
                        }
                      />
                    ))}
                </div>
                <small>
                  仅对最终解出的题累计首次 AC 前的错误。站内自测不计罚时。默认规则采用 2026
                  年世界总决赛计分示例。
                </small>
              </div>
            </details>
            <PickProblems items={bank} selected={selected} change={pick} />
            {!!links.length && (
              <Banner>
                {rules.external
                  ? '比赛期间可在新标签页打开原题，登录和提交请在原站完成。'
                  : '本场关闭原题链接。请提前准备有权使用的题面，或在线下读题。'}
              </Banner>
            )}
            {!allow && (
              <small className="danger">时长需为 1 到 1440 的整数，计罚需为 0 到 180 的整数。</small>
            )}
            <button
              className="primary large"
              onClick={() => start()}
              disabled={!allow || !name.trim() || !selected.length || busy}
            >
              <Play />
              开始计时
            </button>
          </div>
          <aside className="stack">
            <div className="card stack">
              <h2>第一次模拟</h2>
              <p className="muted">
                挑两道能上手的题和一道挑战题，预留最后十分钟核对版本。只记录本人手填结果。
              </p>
              <button onClick={() => study('icpc-2')}>三人共用一台电脑怎么安排</button>
              <button onClick={() => study('icpc-8')}>提交前检查</button>
            </div>
            <div className="card stack">
              <h2 className="row">
                <Printer />
                赛前资料
              </h2>
              <p className="muted small">分工表与提交清单按当前选题生成。打印前请核实本场资料限制。</p>
              {sheetError ? (
                <small className="danger">{sheetError}</small>
              ) : (
                <Toggle
                  label={'附上个人资料索引（' + (sheet?.items.length || 0) + ' 项）'}
                  value={index}
                  disabled={!sheet?.items.length}
                  onChange={include}
                />
              )}
              {index && (
                <small className="muted">只打印模板、片段与收藏的索引，不包含源码或笔记正文。</small>
              )}
              <button onClick={() => window.print()}>
                <Printer />
                打印训练单
              </button>
            </div>
            <div className="card stack">
              <h2>历史比赛</h2>
              {!list.history.length && <p className="muted">结束后可回看时间轴，或从空白草稿限时重练。</p>}
              {list.history.map((row) => (
                <div key={row.id} className="stack tight divide">
                  <strong>{row.name}</strong>
                  <span className="muted small">
                    {dateTime(row.created)} · {row.minutes} 分钟 · {row.problems.length} 题
                  </span>
                  <div className="row">
                    <button onClick={() => go('contest', row.id)}>复盘</button>
                    <button disabled={busy} onClick={() => start(row.id)}>
                      <RotateCcw />
                      重练
                    </button>
                  </div>
                </div>
              ))}
            </div>
          </aside>
        </div>
      </div>
      <Paper
        name={name}
        minutes={minutes}
        rules={rules}
        problems={selected}
        names={names}
        index={index ? sheet?.items : []}
      />
    </>
  )
}

// Keep edits outside the tab subtree. A save already in flight can settle only
// the exact generation it sent. Everything newer remains queued on its own base.
type Pending = {
  action: 'board' | 'review' | 'reviewProblem'
  base: string
  ref: string
  fields?: Board
  review?: string
}
type Sync = 'saved' | 'pending' | 'saving' | 'error' | 'conflict'
type Conflict = { key: string; remote: Detail }
const summaryKey = '!summary'
const saveTitle: Record<Sync, string> = {
  saved: '已同步',
  pending: '待保存',
  saving: '保存中',
  error: '未保存',
  conflict: '版本冲突',
}
const baseOf = (item: Detail, key: string) =>
  key === summaryKey ? item.reviewVersion : item.boardVersions[key]
function useTraining(data: Detail) {
  const { user, reload } = useSite()
  const path = '/contests/' + data.id
  const [race, setRace] = useState(data)
  const server = useRef(data)
  const syncPoint = useRef(performance.now())
  const [sync, setSync] = useState<Sync>('saved')
  const [warning, warn] = useState('')
  const [conflict, setConflict] = useState<Conflict>()
  const [busy, setBusy] = useState(false)
  const lock = useRef(false)
  const drafts = useRef(new Map<string, Pending>())
  const edits = useRef(0)
  const [, paint] = useState(0)
  const timer = useRef<number | undefined>(undefined)
  const mounted = useRef(true)
  const queue = useRef(Promise.resolve())
  const blocked = useRef(false)
  const accept = useCallback(
    (row: Detail) => {
      const justFinished = !server.current.finished && row.finished
      server.current = row
      syncPoint.current = performance.now()
      if (!mounted.current) return
      setRace(row)
      if (justFinished) {
        activeChanged()
        reload()
      }
    },
    [reload],
  )
  const enqueue = useCallback((action: () => Promise<void>) => {
    const result = queue.current.then(action)
    queue.current = result.catch(() => {})
    return result
  }, [])
  const commit = useCallback(async () => {
    if (blocked.current) throw new Error('请核对两个版本后再继续。')
    if (!drafts.current.size) return
    if (mounted.current) {
      setSync('saving')
      warn('')
    }
    while (drafts.current.size) {
      if (getActor() !== user.id) throw new Error('当前账号已切换。')
      const [key, patch] = drafts.current.entries().next().value!
      try {
        const next = await post<Detail>(path, { ...patch, keepLateNote: patch.action === 'board' })
        const current = drafts.current.get(key)
        if (current === patch) drafts.current.delete(key)
        else if (current) drafts.current.set(key, { ...current, base: baseOf(next, key) })
        accept(next)
        if (next.lateSaved && mounted.current) flash('已到截止时间，刚才的改动另存为赛后补记。', 'info')
      } catch (e) {
        if (mounted.current) {
          setSync('error')
          warn(msg(e))
          if (e instanceof ApiError && (e.code === 'board_conflict' || e.code === 'contest_ended')) {
            const remote = await api<Detail>(path)
            blocked.current = true
            setConflict({ key, remote })
            setSync('conflict')
          }
        }
        throw e
      }
    }
    if (mounted.current) {
      setSync('saved')
      paint(++edits.current)
    }
  }, [accept, path, user.id])
  const save = useCallback(() => {
    window.clearTimeout(timer.current)
    return enqueue(commit)
  }, [commit, enqueue])
  const edit = useCallback(
    (key: string, value: Board | string) => {
      const prev = drafts.current.get(key)
      const base = prev?.base || baseOf(server.current, key)
      const item: Pending =
        typeof value === 'string'
          ? { action: 'review', base, ref: server.current.focus, review: value }
          : {
              action: server.current.finished ? 'reviewProblem' : 'board',
              base,
              ref: key,
              fields: { ...prev?.fields, ...value },
            }
      drafts.current.set(key, item)
      paint(++edits.current)
      if (blocked.current) return
      setSync('pending')
      window.clearTimeout(timer.current)
      const until =
        Date.parse(server.current.ends) -
        Date.parse(server.current.server) -
        (performance.now() - syncPoint.current)
      timer.current = window.setTimeout(
        () => save().catch(() => {}),
        !server.current.finished && until <= 4000 ? 0 : 450,
      )
    },
    [save],
  )
  const resolve = (keep: boolean) => {
    if (!conflict) return
    const { key, remote } = conflict
    const local = drafts.current.get(key)
    if (local && keep) {
      if (remote.finished && local.action === 'board') {
        // The cutoff is immutable. Late notes need an explicit post-race save.
        const old = remote.board[key]?.reviewEvidence || ''
        const text = [old, '计时结束后补记', describe(local.fields || {})].filter(Boolean).join('\n')
        if (text.length > 2000) return flash('补记超过 2000 字，请先复制本页内容再重载。', 'error')
        drafts.current.set(key, {
          action: 'reviewProblem',
          ref: key,
          fields: { reviewEvidence: text },
          base: baseOf(remote, key),
        })
      } else drafts.current.set(key, { ...local, base: baseOf(remote, key) })
    } else drafts.current.delete(key)
    blocked.current = false
    setConflict(undefined)
    setSync(drafts.current.size ? 'pending' : 'saved')
    warn('')
    if (remote.finished && !server.current.finished) {
      server.current = remote
      setRace(remote)
      save()
        .then(() => {
          activeChanged()
          reload()
        })
        .catch(fail)
    } else {
      accept(remote)
      save().catch(fail)
    }
  }
  const guard = useCallback(
    async (fn: () => Promise<void> | void) => {
      if (lock.current) throw new Error('正在同步本场记录，请稍候。')
      lock.current = true
      setBusy(true)
      try {
        window.clearTimeout(timer.current)
        await enqueue(async () => {
          const wasRunning = !server.current.finished
          await commit()
          if (wasRunning && server.current.finished) return
          if (mounted.current && getActor() === user.id) await fn()
        })
      } finally {
        lock.current = false
        if (mounted.current) setBusy(false)
      }
    },
    [commit, enqueue, user.id],
  )
  const send = (payload: object) =>
    guard(async () => {
      const next = await post<Detail>(path, payload)
      accept(next)
    })
  const refresh = useCallback(
    () => guard(async () => accept(await api<Detail>(path))),
    [accept, path, guard],
  )
  useEffect(() => {
    mounted.current = true
    const saveHidden = () => {
      if (document.hidden) save().catch(() => {})
    }
    const saveOnline = () => save().catch(() => {})
    const before = (e: BeforeUnloadEvent) => {
      if (drafts.current.size) {
        e.preventDefault()
        e.returnValue = true
      }
    }
    window.addEventListener('beforeunload', before)
    window.addEventListener('online', saveOnline)
    document.addEventListener('visibilitychange', saveHidden)
    window.dispatchEvent(new CustomEvent('cb:guard', { detail: save }))
    return () => {
      mounted.current = false
      window.clearTimeout(timer.current)
      window.dispatchEvent(new CustomEvent('cb:guard', { detail: null }))
      window.removeEventListener('beforeunload', before)
      window.removeEventListener('online', saveOnline)
      document.removeEventListener('visibilitychange', saveHidden)
      if (drafts.current.size && !blocked.current && getActor() === user.id) save().catch(fail)
    }
  }, [save, user.id])
  const board = { ...race.board }
  for (const [key, item] of drafts.current) if (item.fields) board[key] = { ...board[key], ...item.fields }
  const review = drafts.current.get(summaryKey)?.review ?? race.review
  const pending = conflict ? drafts.current.get(conflict.key) : undefined
  return {
    race,
    board,
    review,
    edit,
    sync,
    save,
    guard,
    send,
    busy,
    warning,
    conflict,
    pending,
    resolve,
    refresh,
  }
}

function describe(fields: Board) {
  return Object.entries(fields)
    .map(([key, value]) => {
      const text = Array.isArray(value)
        ? value
            .map((v, i) => (v ? i + 1 : ''))
            .filter(Boolean)
            .join('、') || '未勾选'
        : value
      return (
        (key.startsWith('late:') ? '赛后补记 · ' + boardFields[key.slice(5)] : boardFields[key] || key) +
        '　' +
        text
      )
    })
    .join('\n')
}

function ConflictPanel({ state }: { state: ReturnType<typeof useTraining> }) {
  const { conflict, pending, warning } = state
  if (!conflict || !pending) return warning ? <Banner>{warning}</Banner> : null
  const { remote, key } = conflict
  const late = remote.finished && pending.action === 'board'
  const local = pending.review ?? describe(pending.fields || {})
  const fromServer = key === summaryKey ? remote.review : describe(remote.board[key] || {})
  return (
    <section className="card stack race-conflict" role="alert">
      <h3>{late ? '计时已结束，请保留未同步内容' : '同一份记录在别处有更新'}</h3>
      <p>{warning}</p>
      <div className="form-grid">
        <label>
          本页尚未同步的改动
          <textarea readOnly rows={4} value={local} />
        </label>
        <label>
          已同步的版本
          <textarea readOnly rows={4} value={fromServer} />
        </label>
      </div>
      <div className="row wrap">
        <button className="primary" onClick={() => state.resolve(true)}>
          {late ? '转入赛后补记' : '保留本页改动'}
        </button>
        <button onClick={() => state.resolve(false)}>采用已同步版本</button>
        <CopyButton text={local} label="复制本页内容" />
      </div>
    </section>
  )
}

type Train = ReturnType<typeof useTraining>
function textOf(fields: Board, key: string) {
  return typeof fields[key] === 'string' ? (fields[key] as string) : ''
}
function BoardPane({ state, refId }: { state: Train; refId: string }) {
  const { race, board, edit, busy, send } = state
  const fields = board[refId] || {}
  const disabled = !!race.finished || busy
  const input = (key: string, rows = 0, wide = false, placeholder = '') => {
    const props = {
      disabled,
      maxLength: key === 'switchReason' ? 600 : 2000,
      value: textOf(fields, key),
      placeholder,
      onChange: (e: { target: { value: string } }) => edit(refId, { [key]: e.target.value }),
    }
    return (
      <label key={key} className={wide ? 'span' : ''}>
        {boardFields[key]}
        {rows ? (
          <textarea {...props} rows={rows} />
        ) : (
          <input {...props} inputMode={key === 'estimate' ? 'numeric' : 'text'} />
        )}
      </label>
    )
  }
  const toggleList = (key: string, list: string[]) => (
    <div className="stack tight">
      {list.map((label, i) => (
        <Toggle
          key={i}
          label={label}
          disabled={disabled}
          value={!!fields[key]?.[i]}
          onChange={(v) => edit(refId, { [key]: list.map((_, j) => (i === j ? v : !!fields[key]?.[j])) })}
        />
      ))}
    </div>
  )
  return (
    <div className="stack race-form">
      {!race.finished && (
        <small className="muted">自动同步。截止后才到达服务器的改动将单独保留在赛后复盘。</small>
      )}
      <div className="race-three">{['reader', 'implementer', 'reviewer'].map((k) => input(k))}</div>
      <div className="form-grid">
        {input('estimate', 0, false, '含测试时间')}
        {input('queue', 0, false, '谁准备好后接手')}
      </div>
      <div className="form-grid">
        {input('confirmed', 2, true, '目标、思路与已有证据')}
        {input('risk', 2)}
        {input('todo', 2)}
      </div>
      <details>
        <summary>读题检查与五行思路</summary>
        {toggleList('readChecks', readChecks)}
        <div className="form-grid">
          {['inputs', 'outputs', 'bounds', 'brute', 'bottleneck'].map((k) =>
            input(k, 2, k === 'bottleneck'),
          )}
        </div>
      </details>
      <section className="stack divide">
        <div className="between wrap">
          <h3>换题交接</h3>
          <small className="muted">连续卡住时，给接手的人留一条可验证的线索。</small>
        </div>
        <div className="form-grid">
          {input('hypothesis', 2)}
          {input('counterexample', 2)}
          {input('excluded', 2)}
          {input('next', 2)}
          {input('switchReason', 2, true, '换题时将这段理由一并记入时间轴')}
        </div>
        {!race.finished && (
          <div>
            <button
              onClick={() =>
                send({
                  action: 'handoff',
                  ref: refId,
                  detail:
                    textOf(fields, 'switchReason') ||
                    textOf(fields, 'next').slice(0, 600) ||
                    '已更新交接表',
                }).catch(fail)
              }
              disabled={busy}
            >
              <ClipboardCheck />
              记入交接
            </button>
          </div>
        )}
      </section>
      <h3 className="divide">提交前核对</h3>
      {toggleList('checklist', checks)}
      {!race.finished && (
        <button
          className="primary"
          disabled={busy || state.sync === 'conflict'}
          onClick={() =>
            state
              .save()
              .then(() => flash('分工与检查表已同步'))
              .catch(fail)
          }
        >
          保存分工与检查表
        </button>
      )}
    </div>
  )
}

function Waiting({
  state,
  refId,
  switchTo,
}: {
  state: Train
  refId: string
  switchTo: (id: string) => void
}) {
  const { race, board, busy, send } = state
  const [candidate, setCandidate] = useState(refId)
  useEffect(() => setCandidate(refId), [refId])
  const waiting = race.waiting
  const closed = !!race.finished
  const action = (action: string, ref: string) => send({ action, ref }).catch(fail)
  return (
    <section className="card stack">
      <div className="between">
        <h3 className="row">
          <ListOrdered />
          上机队列
        </h3>
        <Badge>{waiting.length} 题</Badge>
      </div>
      {!waiting.length && (
        <p className="muted small">
          {closed ? '本场结束时没有等候题目。' : '思路就绪时加入队列。下一位可以先在纸上检查边界。'}
        </p>
      )}
      {waiting.map((ref, i) => {
        const title = letterFor(race, ref) + ' · ' + race.names[ref]
        const details = [
          board[ref]?.implementer,
          board[ref]?.estimate ? board[ref].estimate + ' 分钟' : '',
          board[ref]?.queue,
        ].filter(Boolean)
        return (
          <div className="race-queue row tight" key={ref}>
            <button
              className="text grow"
              title={title}
              aria-label={(closed ? '查看排队题 ' : '开始上机 ') + title}
              disabled={busy}
              onClick={() => switchTo(ref)}
            >
              <span className="truncate">{title}</span>
              {!!details.length && <small className="truncate muted">{details.join(' · ')}</small>}
            </button>
            {!closed && (
              <>
                <button
                  className="icon ghost"
                  disabled={busy || !i}
                  aria-label={'上移 ' + title}
                  onClick={() => action('promote', ref)}
                >
                  <ArrowUp />
                </button>
                <button
                  className="icon ghost"
                  disabled={busy}
                  aria-label={'移出 ' + title}
                  onClick={() => action('dequeue', ref)}
                >
                  <X />
                </button>
              </>
            )}
          </div>
        )
      })}
      {!closed && (
        <div className="row wrap race-add-seat">
          <select aria-label="待排题目" value={candidate} onChange={(e) => setCandidate(e.target.value)}>
            {race.problems.map((ref, i) => (
              <option key={ref} value={ref}>
                {letter(i)} · {race.names[ref]}
              </option>
            ))}
          </select>
          <button
            className="small"
            disabled={busy || waiting.includes(candidate)}
            onClick={() => action('enqueue', candidate)}
          >
            {waiting.includes(candidate) ? '已排队' : '加入队列'} · {letterFor(race, candidate)}
          </button>
          {waiting.length > 0 && (
            <button className="small" disabled={busy} onClick={() => switchTo(waiting[0])}>
              <Play />
              下一题上机
            </button>
          )}
        </div>
      )}
    </section>
  )
}

function Timeline({ state, refId, minutes }: { state: Train; refId: string; minutes: number }) {
  const { race, busy, send } = state
  const [only, filter] = useState(false)
  const [kind, action] = useState('read')
  const [forms, edit] = useState<Record<string, string>>({})
  const [verdict, mark] = useState('WA')
  const [minute, stamp] = useState('')
  const [correct, correcting] = useState<EventItem>()
  const closed = !!race.finished
  const op = closed ? 'verdict' : kind
  const key = refId + '/' + op
  const text = forms[key] || ''
  const remove = () => {
    correcting(undefined)
    stamp('')
    mark('WA')
  }
  useEffect(() => {
    remove()
  }, [refId])
  const submit = async () => {
    if (op === 'verdict') {
      const event = correct?.id
      await send({
        action: correct ? 'editVerdict' : closed ? 'lateVerdict' : 'verdict',
        ref: correct?.ref || refId,
        detail: verdict,
        minute: minute ? Number(minute) : undefined,
        event,
        before: correct ? [correct.minute, correct.detail] : undefined,
      })
      remove()
    } else {
      await send({ action: op, ref: refId, detail: text })
      edit((old) => ({ ...old, [key]: '' }))
    }
  }
  const eventsToShow = race.events
    .filter((e) => !only || e.ref === refId)
    .sort((a, b) => b.minute - a.minute || b.id - a.id)
  const toggleVerdict = (event: EventItem) => {
    const restore = event.kind === 'voided'
    send({
      action: restore ? 'restoreVerdict' : 'voidVerdict',
      ref: event.ref,
      event: event.id,
      before: [event.minute, event.detail],
    })
      .then(() => {
        if (correct?.id === event.id) remove()
        flash(restore ? '已恢复这条手记。' : '已撤回，原记录可以恢复。')
      })
      .catch(fail)
  }
  const miss =
    minute !== '' && (!Number.isInteger(Number(minute)) || Number(minute) < 0 || Number(minute) > minutes)
  return (
    <div className="stack">
      <form
        className="race-action stack"
        onSubmit={(e) => {
          e.preventDefault()
          submit().catch(fail)
        }}
      >
        <div className="row wrap">
          {closed ? (
            <strong>{correct ? '更正手记' : '补记比赛结果'}</strong>
          ) : (
            <select
              aria-label="事件类型"
              value={kind}
              onChange={(e) => {
                action(e.target.value)
                remove()
              }}
            >
              {['read', 'queue', 'handoff', 'check', 'verdict', 'note'].map((k) => (
                <option key={k} value={k}>
                  {events[k]}
                </option>
              ))}
            </select>
          )}
          {op === 'verdict' ? (
            <>
              <Badge>
                {letterFor(race, correct?.ref || refId)} · {race.names[correct?.ref || refId]}
              </Badge>
              <select aria-label="手记结果" value={verdict} onChange={(e) => mark(e.target.value)}>
                {grades.map((k) => (
                  <option key={k}>{k}</option>
                ))}
              </select>
              <input
                aria-label="第几分钟提交"
                type="number"
                min={0}
                max={minutes}
                placeholder={'第 ' + minutes + ' 分钟'}
                value={minute}
                required={closed}
                onChange={(e) => stamp(e.target.value)}
              />
            </>
          ) : (
            <input
              className="grow"
              maxLength={600}
              disabled={busy}
              placeholder="决策、换题理由或当前进展"
              value={text}
              onChange={(e) => edit({ ...forms, [key]: e.target.value })}
            />
          )}
          <button
            type="submit"
            className="primary"
            disabled={busy || (op === 'verdict' && (miss || (closed && !minute)))}
          >
            {correct ? '保存更正' : closed ? '补记结果' : '添加记录'}
          </button>
          {correct && (
            <button type="button" onClick={remove}>
              取消更正
            </button>
          )}
        </div>
        {op === 'verdict' && (
          <small className={miss ? 'danger' : 'muted'}>
            填第 0 到 {minutes} 分钟之间的实际提交时刻。仅修改本场手记，自测和学习记录不会被记作原站 AC。
          </small>
        )}
      </form>
      <div className="between wrap">
        <h3>决策时间轴</h3>
        <Toggle label="仅看本题" value={only} onChange={filter} />
      </div>
      {closed && (
        <div className="row tight muted small">
          <Clock3 />
          {race.expired ? '计时到期' : '主动结束'} · {dateTime(race.finished)} · 离机{' '}
          {clock(race.restSeconds)}
        </div>
      )}
      <div className="race-events">
        {eventsToShow.map((event) => (
          <div key={event.id} className="race-event">
            <strong className="mono">{event.minute}′</strong>
            <Badge
              tone={
                event.kind === 'verdict'
                  ? event.detail === 'AC'
                    ? 'ok'
                    : 'warn'
                  : event.kind === 'focus'
                    ? 'info'
                    : ''
              }
            >
              {events[event.kind] || event.kind}
            </Badge>
            <span className="race-event-text">
              <span>
                <b>{letterFor(race, event.ref)}</b> · {race.names[event.ref]}
              </span>
              {event.detail && <span className="muted">{event.detail}</span>}
            </span>
            {(event.kind === 'verdict' || event.kind === 'voided') && (
              <div className="row tight wrap race-amend">
                {event.kind === 'verdict' && (
                  <button
                    className="small text"
                    disabled={busy}
                    onClick={() => {
                      action('verdict')
                      correcting(event)
                      stamp(String(event.minute))
                      mark(event.detail)
                    }}
                  >
                    更正
                  </button>
                )}
                <button className="small text" disabled={busy} onClick={() => toggleVerdict(event)}>
                  {event.kind === 'voided' ? '恢复手记' : '撤回'}
                </button>
              </div>
            )}
          </div>
        ))}
        {!eventsToShow.length && <Empty>还没有本题的时间记录。</Empty>}
      </div>
    </div>
  )
}

function Debrief({ state, refId }: { state: Train; refId: string }) {
  const { race, board, edit, send, guard, busy } = state
  const item = board[refId] || {}
  const [minutes, time] = useState(race.minutes)
  const [single, pick] = useState(false)
  const saved = race.drafts[refId] || []
  const late = Object.fromEntries(Object.entries(item).filter(([key]) => key.startsWith('late:')))
  const copy = (draft: Draft) =>
    guard(async () => {
      const data = await post<{ workspace: number; created: boolean }>('/contests/' + race.id, {
        action: 'practice',
        ref: refId,
        snapshot: draft.snapshot,
      })
      flash(data.created ? '已建立复盘副本，比赛原稿和日常草稿保持不变。' : '继续已有的复盘副本。')
      work('w' + data.workspace)
    })
  const retry = () =>
    guard(async () => {
      const next = await post<Detail>('/contests/start', {
        retry: race.id,
        minutes,
        problems: single ? [refId] : race.problems,
      })
      activeChanged()
      go('contest', next.id)
    })
  return (
    <div className="stack">
      {!!Object.keys(late).length && (
        <section className="stack tight">
          <h3>计时后收到的补记</h3>
          <p className="muted small">以下改动在计时结束后才同步，已和赛时交接表分开保存。</p>
          <textarea rows={4} aria-label="赛后补记" readOnly value={describe(late)} />
          <div>
            <CopyButton text={describe(late)} label="复制补记" />
          </div>
        </section>
      )}
      <section className="stack">
        <div className="between wrap">
          <h3>截止前的原稿</h3>
          <small className="muted">每种语言最后同步的版本</small>
        </div>
        {!saved.length && (
          <p className="muted">本场没有这道题的同步稿。可打开日常练习，或从空白草稿限时重做。</p>
        )}
        {saved.map((draft) => (
          <div className="race-source between wrap" key={draft.workspace}>
            <span>
              <strong>
                {language[draft.language] || draft.language} · v{draft.version}
              </strong>
              <small className="block muted">{dateTime(draft.saved)}</small>
            </span>
            <button className="primary" disabled={busy} onClick={() => copy(draft).catch(fail)}>
              <FileText />
              打开原稿的复盘副本
            </button>
          </div>
        ))}
        <p className="muted small">
          从赛时快照建立单独的多文件副本。再次打开会继续上次的副本，讲题和复测由你主动发起。
        </p>
        <div className="row wrap">
          <button disabled={busy} onClick={() => guard(() => work(refId)).catch(fail)}>
            开始练习与讲题
          </button>
          <button
            disabled={busy}
            onClick={() =>
              send({ action: 'plan', ref: refId })
                .then(() => {
                  flash('已安排隔日补题')
                  window.dispatchEvent(new Event('cb:refresh'))
                })
                .catch(fail)
            }
          >
            加入明日补题
          </button>
        </div>
      </section>
      <section className="stack divide">
        <h3>本题复盘</h3>
        <label>
          补题分组
          <select
            value={textOf(item, 'reviewGap')}
            disabled={busy}
            onChange={(e) => edit(refId, { reviewGap: e.target.value })}
          >
            <option value="">尚未分类</option>
            {['本来能拿却丢了', '少一个观察', '需要较多新知识', '已独立完成'].map((v) => (
              <option key={v}>{v}</option>
            ))}
          </select>
        </label>
        {['reviewCause', 'reviewEvidence', 'reviewAction'].map((k, i) => (
          <label key={k}>
            {boardFields[k]}
            <textarea
              rows={2}
              disabled={busy}
              maxLength={2000}
              placeholder={
                [
                  '指出第一次偏离题意或推导的位置',
                  '记录失败输入、当时的猜想与能区分两者的证据',
                  '写一条下次碰到同类条件时要做的检查',
                ][i]
              }
              value={textOf(item, k)}
              onChange={(e) => edit(refId, { [k]: e.target.value })}
            />
          </label>
        ))}
        <label>
          整场总结
          <textarea
            rows={3}
            value={state.review}
            disabled={busy}
            maxLength={16000}
            placeholder="读题顺序、换题理由、机时分配与下次要改的习惯"
            onChange={(e) => edit(summaryKey, e.target.value)}
          />
        </label>
        <button
          onClick={() =>
            state
              .save()
              .then(() => flash('赛后复盘已保存'))
              .catch(fail)
          }
          disabled={busy}
        >
          保存复盘
        </button>
      </section>
      <section className="stack divide">
        <h3>从空白草稿重新计时</h3>
        <p className="muted small">
          采用无 AI、无外部资料的单机模拟，允许站内自测。沿用计罚规则，原场记录保留。
        </p>
        <div className="form-grid">
          <label>
            重练范围
            <select value={single ? 'one' : 'all'} onChange={(e) => pick(e.target.value === 'one')}>
              <option value="all">原题组 · {race.problems.length} 题</option>
              <option value="one">仅选中题目 · {letterFor(race, refId)}</option>
            </select>
          </label>
          <label>
            重练时长（分钟）
            <input
              type="number"
              min={1}
              max={1440}
              value={minutes || ''}
              onChange={(e) => time(+e.target.value)}
            />
          </label>
        </div>
        <button
          disabled={busy || !Number.isInteger(minutes) || minutes < 1 || minutes > 1440}
          onClick={() => retry().catch(fail)}
        >
          <RotateCcw />
          限时重练
        </button>
      </section>
    </div>
  )
}

function ScoreTable({ race }: { race: Detail }) {
  return (
    <details className="race-rules">
      <summary>
        成绩与本场规则 · 末次通过 {race.score.last == null ? '暂无' : race.score.last + '′'}
      </summary>
      <p className="muted small">
        计罚结果 {race.rules.counted.join(' / ') || '无'}，每次 {race.rules.penalty}{' '}
        分钟。只计首次通过前的应罚拒绝，未解决题目不加罚时。
      </p>
      <p className="muted small">
        站内自测{race.rules.selfTest ? '可用' : '关闭'} ·{' '}
        {limits.map(([key, label]) => label + (race.rules[key] ? '可用' : '关闭')).join(' · ')}
      </p>
      <div className="race-table">
        <table>
          <thead>
            <tr>
              <th>题目</th>
              <th>应罚拒绝</th>
              <th>首次通过</th>
              <th>计入罚时</th>
            </tr>
          </thead>
          <tbody>
            {race.score.rows.map((row, i) => (
              <tr key={row.ref}>
                <td>
                  {letter(i)} · {race.names[row.ref]}
                </td>
                <td>{row.misses}</td>
                <td>{row.solved ? row.minute + '′' : '—'}</td>
                <td>{row.penalty}′</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  )
}

function RaceView({ data }: { data: Detail }) {
  const state = useTraining(data)
  const { race, board, send, guard, refresh, sync, busy } = state
  const [selected, select] = useState(data.focus)
  const [tab, change] = useState(data.finished ? 'review' : 'log')
  const [now, tick] = useState(() => Date.parse(data.server))
  const closed = !!race.finished
  const refId = selected
  const until = Date.parse(race.ends)
  const remaining = Math.max(0, (until - now) / 1000)
  const elapsed = closed
    ? race.elapsedSeconds
    : Math.min(race.minutes * 60, Math.max(0, Math.floor((now - Date.parse(race.created)) / 1000)))
  const minutes = Math.floor(elapsed / 60)
  const timeFor = (ref: string) =>
    race.focusSeconds[ref] +
    (!closed && !race.paused && race.focus === ref ? Math.max(0, elapsed - race.elapsedSeconds) : 0)
  const blocked = busy || sync === 'conflict'
  const [retry, again] = useState(false)
  const checking = useRef(false)
  useEffect(() => {
    if (closed) return
    const origin = performance.now(),
      base = Date.parse(race.server)
    const next = () => tick(base + performance.now() - origin)
    next()
    const timer = window.setInterval(next, 500)
    return () => clearInterval(timer)
  }, [race.server, closed])
  useEffect(() => {
    if (closed || blocked || retry || remaining > 0 || checking.current) return
    checking.current = true
    refresh()
      .catch((e) => {
        again(true)
        fail(e)
      })
      .finally(() => {
        checking.current = false
      })
  }, [closed, blocked, retry, remaining, refresh])
  const switchTo = (ref: string) => {
    if (closed) {
      select(ref)
      return
    }
    const reason = textOf(board[race.focus] || {}, 'switchReason')
      .trim()
      .slice(0, 600)
    send({ action: 'focus', ref, handoff: ref !== race.focus ? reason : undefined })
      .then(() => select(ref))
      .catch(fail)
  }
  const open = () =>
    guard(async () => {
      if (race.paused || race.focus !== refId)
        await post('/contests/' + race.id, { action: 'focus', ref: refId })
      work(refId)
    })
  function end() {
    if (!confirm('确认结束比赛？计时记录和赛时稿会保留，之后可以从空白副本重练。')) return
    send({ action: 'end', ref: refId })
      .then(() => {
        select(refId)
        change('review')
      })
      .catch(fail)
  }
  const viewTab = (next: string) => {
    if (tab === next) return
    change(next)
    state.save().catch(fail)
  }
  return (
    <>
      <div className="race-screen">
        <Heading
          title={race.name}
          sub={modes[race.mode] + ' · ' + race.minutes + ' 分钟 · 每次计罚 ' + race.rules.penalty + ' 分钟'}
        >
          <button onClick={() => guard(() => window.print()).catch(fail)} disabled={blocked}>
            <Printer />
            打印分工表
          </button>
          {closed ? (
            <button disabled={blocked} onClick={() => guard(() => go('contest')).catch(fail)}>
              全部比赛
            </button>
          ) : (
            <button className="negative" disabled={blocked} onClick={end}>
              <Flag />
              结束比赛
            </button>
          )}
        </Heading>
        <ConflictPanel state={state} />
        {!closed && race.focus !== refId && !busy && (
          <Banner>另一标签页已切换计时题目。此页的记录仍属于当前选中的题目，重新选择即可继续计时。</Banner>
        )}
        {retry && <button onClick={() => again(false)}>重新核对服务器计时</button>}
        <section className="race-summary card">
          <div className="race-overview">
            <div>
              <small>{closed ? '实际用时' : '剩余时间'}</small>
              <strong className={'mono ' + (!closed && remaining <= 600 ? 'race-soon' : 'accent')}>
                {period(closed ? elapsed : remaining)}
              </strong>
            </div>
            <div>
              <small>手记通过</small>
              <strong>
                {race.score.solved} / {race.problems.length}
              </strong>
            </div>
            <div>
              <small>总罚时</small>
              <strong>{race.score.penalty} 分钟</strong>
            </div>
            <div>
              <small>{closed ? '计时状态' : '本站 AI'}</small>
              <strong>{closed ? (race.expired ? '计时到期' : '已结束') : '已停用'}</strong>
            </div>
          </div>
          <ScoreTable race={race} />
        </section>
        <div className="race-body">
          <aside className="stack">
            <section className="card stack">
              <div className="between">
                <h2>题组与机时</h2>
                <button
                  className="icon ghost"
                  disabled={blocked}
                  aria-label="刷新比赛记录"
                  onClick={() => refresh().catch(fail)}
                >
                  <RefreshCcw />
                </button>
              </div>
              <div className="race-list">
                {race.score.rows.map((row, i) => (
                  <button
                    key={row.ref}
                    className="race-item"
                    aria-pressed={row.ref === refId}
                    aria-label={letter(i) + ' · ' + race.names[row.ref]}
                    disabled={blocked}
                    onClick={() => switchTo(row.ref)}
                  >
                    <b>{letter(i)}</b>
                    <span className="grow truncate">
                      {race.names[row.ref]}
                      <small className="muted mono block">{clock(timeFor(row.ref))}</small>
                    </span>
                    {row.solved ? (
                      <Badge tone="ok">
                        <Check />
                        {row.penalty}′
                      </Badge>
                    ) : row.misses ? (
                      <Badge tone="warn">−{row.misses}</Badge>
                    ) : null}
                  </button>
                ))}
              </div>
              {!closed && (
                <>
                  <button className="primary" disabled={blocked} onClick={() => open().catch(fail)}>
                    进入所选题目 <ArrowRight />
                  </button>
                  <button
                    disabled={blocked}
                    onClick={() =>
                      send({ action: race.paused ? 'focus' : 'break', ref: refId }).catch(fail)
                    }
                  >
                    {race.paused ? <Play /> : <Pause />}
                    {race.paused ? '继续计入本题' : '暂时离机'}
                  </button>
                  <small className={'muted' + (race.paused ? '' : ' race-advice')}>
                    {race.paused
                      ? '离机时间不计入单题，比赛倒计时仍在继续。'
                      : '机时按当前选中题目统计。切题会保存当前交接表。'}
                  </small>
                </>
              )}
              {closed && (
                <small className="muted">按每次切题至换题或离机的时长统计，仅作时间分配参考。</small>
              )}
            </section>
            <Waiting state={state} refId={refId} switchTo={switchTo} />
          </aside>
          <section className="card stack race-panel">
            <div className="between wrap">
              <h2>
                {letterFor(race, refId)} · {race.names[refId]}
              </h2>
              <small
                className={
                  'row tight ' +
                  (sync === 'saved'
                    ? 'accent'
                    : sync === 'conflict' || sync === 'error'
                      ? 'danger'
                      : 'muted')
                }
                aria-live="polite"
              >
                {sync === 'saved' && <CheckCircle2 />}
                {saveTitle[sync]}
                {sync === 'error' && (
                  <button className="link" onClick={() => state.save().catch(fail)}>
                    重试
                  </button>
                )}
              </small>
            </div>
            <div className="bar-tabs">
              <button className={tab === 'log' ? 'active' : ''} onClick={() => viewTab('log')}>
                <History />
                时间轴
              </button>
              <button className={tab === 'desk' ? 'active' : ''} onClick={() => viewTab('desk')}>
                <ListChecks />
                读题、分工与交接
              </button>
              {closed && (
                <button className={tab === 'review' ? 'active' : ''} onClick={() => viewTab('review')}>
                  <PenLine />
                  赛后复盘
                </button>
              )}
            </div>
            <div hidden={tab !== 'log'}>
              <Timeline state={state} refId={refId} minutes={minutes} />
            </div>
            {tab === 'desk' && <BoardPane state={state} refId={refId} />}
            {closed && tab === 'review' && <Debrief state={state} refId={refId} />}
          </section>
        </div>
      </div>
      <Paper
        name={race.name}
        minutes={race.minutes}
        rules={race.rules}
        problems={race.problems}
        names={race.names}
        board={board}
        waiting={race.waiting}
      />
    </>
  )
}

export function ContestPage({ id }: { id?: string }) {
  const { activity } = useSite()
  const ref = activity.contest ? String(activity.contest.id) : id
  const list = useData<Listing>(!ref ? '/contests' : null)
  const detail = useData<Detail>(ref ? '/contests/' + encodeURIComponent(ref) : null)
  if (ref)
    return detail.data ? (
      <RaceView key={detail.data.id} data={detail.data} />
    ) : (
      <Load error={detail.error} retry={detail.refresh} />
    )
  if (!list.data) return <Load error={list.error} retry={list.refresh} />
  return list.data.active ? (
    <RaceView key={list.data.active.id} data={list.data.active} />
  ) : (
    <Create list={list.data} />
  )
}
