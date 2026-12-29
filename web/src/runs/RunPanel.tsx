import {
  CheckCheck,
  ChevronDown,
  Clock3,
  FlaskConical,
  Play,
  RefreshCw,
  Settings2,
  Square,
  X,
} from 'lucide-react'
import { useEffect, useImperativeHandle, useRef, useState } from 'react'
import type { Ref } from 'react'
import { api, post } from '../api'
import { Cases, ImportCases } from './Cases'
import { Debugger } from './Debugger'
import { Regressions, Templates } from './Library'
import { grade, message, pending, states } from './logic'
import { History, Results } from './Results'
import {
  defaultPreferences,
  Experiment,
  GenerateCases,
  Laboratories,
  lessons,
  Prepare,
  Settings,
  toolNames,
} from './Tools'
import type { Preferences, Preview, Tool } from './Tools'
import type { Start } from './shared'
import type {
  RunDetails,
  RunOptions,
  RunPanelProps,
  RunPanelRef,
  RunStatus,
  RunSummary,
  TestCase,
} from './types'
import './runs.css'

type Tab = 'sample' | 'custom' | 'results' | 'tools' | 'history'
const firstTab = (p: RunPanelProps): Tab =>
  p.experiment?.options.mode && p.experiment.options.mode !== 'cases'
    ? 'tools'
    : p.samples.length
      ? 'sample'
      : p.cases.length
        ? 'custom'
        : 'sample'
const initialTool = (p: RunPanelProps): Tool => {
  const mode = p.experiment?.options.mode
  return mode === 'stress' || mode === 'interactive' || mode === 'property' ? mode : 'settings'
}
const primary = (p: RunPanelProps) => p.targets.find((t) => t.role === 'main')?.id ?? p.targets[0]?.id ?? ''
const emptyStatus: RunStatus = {
  available: false,
  languages: [],
  environments: {},
  reason: '正在检查隔离节点…',
}

export function RunPanel({ ref, ...props }: RunPanelProps & { ref?: Ref<RunPanelRef> }) {
  const [tab, setTab] = useState<Tab>(() => firstTab(props))
  const [tool, setTool] = useState<Tool>(() => initialTool(props))
  const [index, setIndex] = useState(0)
  const [focus, setFocus] = useState(0)
  const [status, setStatus] = useState<RunStatus>(emptyStatus)
  const [error, report] = useState('')
  const [sending, setSending] = useState(false)
  const [job, setJob] = useState<RunDetails | null>(null)
  const [rows, setRows] = useState<RunSummary[]>([])
  const [pollKey, retry] = useState(0)
  const [preview, setPreview] = useState<Preview>()
  const [settings, configure] = useState<Preferences>(() => ({
    ...defaultPreferences,
    target: primary(props),
    compare: props.experiment?.options.compare ?? defaultPreferences.compare,
  }))
  const latest = useRef(props)
  const root = useRef<HTMLDivElement>(null)
  const mounted = useRef(true)
  const lock = useRef(false)
  const epoch = useRef(0)
  const autoSeen = useRef(props.snapshotId)
  latest.current = props
  const target =
    props.targets.find((t) => t.id === settings.target) ??
    props.targets.find((t) => t.id === primary(props))
  const allowed = status.available && props.allowRun !== false
  const active = pending(job)
  const blocked = !allowed || active || sending
  const availableTools = (Object.keys(toolNames) as Tool[]).filter(
    (k) =>
      (!props.restricted || k === 'settings' || k === 'pairs') &&
      (k !== 'pairs' || (props.allowImport !== false && props.restricted !== 'independent')) &&
      (k !== 'debugger' || props.allowDebug !== false),
  )
  const select = (key: Tool) => {
    if (!availableTools.includes(key)) return
    report('')
    setTool(key)
    setTab('tools')
  }
  function visit(next: Tab) {
    report('')
    setIndex(0)
    setTab(next)
  }
  function expand() {
    latest.current.onExpand?.()
  }
  async function check() {
    try {
      const state = await api<RunStatus>('/runs/status')
      if (!mounted.current) return
      setStatus(state)
      latest.current.onStatus?.(state)
    } catch (e) {
      if (mounted.current) setStatus({ ...emptyStatus, reason: message(e) })
    }
  }
  useEffect(() => {
    mounted.current = true
    void check()
    const listener = () => {
      void check()
    }
    window.addEventListener('focus', listener)
    return () => {
      mounted.current = false
      epoch.current++
      window.removeEventListener('focus', listener)
    }
  }, [props.problemId, props.restricted])
  useEffect(() => {
    if (props.restricted && !availableTools.includes(tool)) {
      setTool('settings')
      setTab('sample')
    }
  }, [props.restricted, tool])
  useEffect(() => {
    const el = root.current?.querySelector('.r-body')
    if (el) el.scrollTop = 0
  }, [tab, tool, job?.id])

  async function show(id: string) {
    if (active || lock.current) return
    const stamp = ++epoch.current
    try {
      const row = await api<RunDetails>('/runs/' + id)
      if (!mounted.current || stamp !== epoch.current) return
      setJob(row)
      setFocus(0)
      visit('results')
    } catch (e) {
      if (mounted.current && stamp === epoch.current) report(message(e))
    }
  }

  useEffect(() => {
    if (tab !== 'history') return
    let valid = true
    void api<{ runs: RunSummary[] }>('/runs/list?problem=' + encodeURIComponent(props.problemId))
      .then((data) => {
        if (valid) setRows(data.runs)
      })
      .catch((e) => {
        if (valid) report(message(e))
      })
    return () => {
      valid = false
    }
  }, [props.problemId, tab, active])

  useEffect(() => {
    if (!job || !active) return
    let valid = true,
      timer: number | undefined,
      misses = 0
    const id = job.id
    async function poll() {
      if (!valid) return
      try {
        const row = await api<RunDetails>('/runs/' + id + '?progress=1')
        if (!valid) return
        if (misses) report('')
        misses = 0
        setJob(row)
        if (pending(row)) timer = window.setTimeout(poll, 550)
        else {
          setFocus(Math.max(0, row.result.cases?.findIndex((item) => grade(item.verdict) === 'fail') ?? 0))
          latest.current.onResult?.(row)
        }
      } catch (e) {
        if (!valid) return
        misses++
        report('状态读取失败，未重新运行。' + message(e))
        if (misses < 4) timer = window.setTimeout(poll, 1600 * misses)
      }
    }
    timer = window.setTimeout(poll, 220)
    return () => {
      valid = false
      window.clearTimeout(timer)
    }
  }, [job?.id, active, pollKey])

  const submit: Start = async (options, frozen, endpoint = '/runs/start') => {
    if (active || lock.current) {
      setTab('results')
      expand()
      return
    }
    if (!allowed) {
      report(status.reason || '当前模式没有启用自测。')
      expand()
      return
    }
    if (!target) {
      report('请先在文件树设置运行目标。')
      return
    }
    report('')
    lock.current = true
    setSending(true)
    const stamp = ++epoch.current
    try {
      const snapshot = frozen ?? (await latest.current.save())
      if (!mounted.current || stamp !== epoch.current) return
      if (!frozen) autoSeen.current = snapshot
      const direct = endpoint === '/runs/start'
      const payload = { ...(direct ? options : {}), snapshot, token: crypto.randomUUID() }
      const row = await post<RunSummary>(endpoint, payload)
      if (!mounted.current || stamp !== epoch.current) return
      setJob({ ...row, config: options, result: {} })
      setFocus(0)
      visit('results')
      expand()
      if (!pending(row)) {
        const full = await api<RunDetails>('/runs/' + row.id)
        if (mounted.current && stamp === epoch.current) {
          setJob(full)
          latest.current.onResult?.(full)
        }
      }
    } catch (e) {
      if (mounted.current && stamp === epoch.current) {
        report(message(e))
        expand()
        void check()
      }
    } finally {
      lock.current = false
      if (mounted.current) setSending(false)
    }
  }

  async function stop() {
    if (!job || !active) return
    const current = job.id
    try {
      const row = await post<RunSummary>('/runs/' + current + '/cancel')
      if (mounted.current) {
        setJob((prev) => (prev?.id === current ? { ...prev, ...row } : prev))
        retry((k) => k + 1)
      }
    } catch (e) {
      if (mounted.current) report(message(e))
    }
  }
  const runCases = (list: TestCase[]) => {
    if (!list.length) {
      report('请先添加用例。')
      return
    }
    const checker =
      settings.compare.mode === 'checker'
        ? (settings.checker ?? props.targets.find((t) => t.role === 'checker')?.id)
        : undefined
    const data: RunOptions = {
      mode: 'cases',
      cases: list,
      target: target?.id,
      build: props.allowDebug === false || target?.language === 'python3' ? 'release' : settings.build,
      compare: settings.compare,
      checker,
      timeMs: settings.timeMs,
      budget: settings.budget,
    }
    void submit(data)
  }
  function samples() {
    expand()
    if (!props.samples.length) {
      visit('custom')
      if (props.cases.length) runCases(props.cases)
      return
    }
    runCases(props.samples)
  }
  function course() {
    if (props.course) void submit({ mode: 'course', target: primary(props) })
  }
  useEffect(() => {
    if (!settings.auto || !props.snapshotId || props.restricted) {
      autoSeen.current = props.snapshotId
      return
    }
    if (
      autoSeen.current === props.snapshotId ||
      blocked ||
      !props.samples.length ||
      props.samples.length > 8
    )
      return
    const pinned = props.snapshotId
    const timer = window.setTimeout(() => {
      if (lock.current || latest.current.snapshotId !== pinned || autoSeen.current === pinned) return
      autoSeen.current = pinned
      // Pin to the exact saved revision. Later edits cannot be silently saved or run.
      void submit(
        {
          mode: 'cases',
          cases: props.samples,
          target: primary(props),
          build: 'release',
          compare: { mode: 'tokens' },
        },
        pinned,
      )
    }, 1250)
    return () => window.clearTimeout(timer)
  }, [props.snapshotId, settings.auto, props.restricted, blocked])

  useImperativeHandle(ref, () => ({
    runSamples: samples,
    runCourse: course,
    showLabs: () => {
      select('labs')
      expand()
    },
    showPrepare: () => {
      select('prepare')
      expand()
    },
    showHistory: (id?: string) => {
      expand()
      if (id) void show(id)
      else visit('history')
    },
    jumpCase: (name: string) => {
      expand()
      const at = job?.result.cases?.findIndex((r) => r.name === name) ?? -1
      if (at >= 0) {
        setFocus(at)
        setTab('results')
        return
      }
      const i = props.samples.findIndex((c) => c.name === name)
      if (i >= 0) {
        setTab('sample')
        setIndex(i)
        return
      }
      const c = props.cases.findIndex((c) => c.name === name)
      if (c >= 0) {
        setTab('custom')
        setIndex(c)
      }
    },
  }))
  function append(list: TestCase[]) {
    if (!list.length) return
    const match = (a: TestCase, b: TestCase) =>
      a.name === b.name && a.input === b.input && a.expected === b.expected
    const fresh = list.filter((c) => !props.cases.some((e) => match(c, e)))
    if (props.cases.length + fresh.length > 64) {
      report('最多保存 64 组用例，请先移除部分旧用例。')
      return
    }
    if (fresh.length) props.onCasesChange([...props.cases, ...fresh])
    setIndex(
      fresh.length
        ? props.cases.length
        : Math.max(
            0,
            props.cases.findIndex((c) => match(c, list[0])),
          ),
    )
    setTab('custom')
    report('')
  }
  function tools() {
    const common = { props, report, submit, blocked, append, show }
    const current = availableTools.includes(tool) ? tool : 'settings'
    return (
      <>
        <div className="r-row">
          <label className="r-inline">
            <Settings2 size={15} />
            <select
              aria-label="选择测试工具"
              value={current}
              onChange={(e) => select(e.target.value as Tool)}
            >
              {availableTools.map((k) => (
                <option key={k} value={k}>
                  {toolNames[k]}
                </option>
              ))}
            </select>
          </label>
          <div className="r-actions">
            {!props.restricted && props.onLesson && (
              <button className="r-link" onClick={() => props.onLesson?.(lessons[current])}>
                学会这个技巧
              </button>
            )}
            {!props.restricted && props.onLab && current !== 'labs' && (
              <button onClick={() => select('labs')}>
                <FlaskConical size={13} />
                创建对拍
              </button>
            )}
          </div>
        </div>
        {current === 'settings' ? (
          <Settings
            props={props}
            status={status}
            value={{ ...settings, target: target?.id ?? '' }}
            onChange={configure}
          />
        ) : current === 'labs' ? (
          <Laboratories props={props} report={report} />
        ) : current === 'pairs' ? (
          <ImportCases files={props.files} append={append} report={report} />
        ) : current === 'generate' ? (
          <GenerateCases append={append} report={report} />
        ) : current === 'prepare' ? (
          <Prepare {...common} preview={preview} update={setPreview} run={job} />
        ) : current === 'debugger' ? (
          <Debugger {...common} status={status} />
        ) : current === 'regression' ? (
          <Regressions {...common} />
        ) : current === 'template' ? (
          <Templates {...common} />
        ) : (
          <Experiment {...common} key={current} tool={current} settings={settings} select={select} />
        )}
      </>
    )
  }
  const items: [Tab, string][] = [
    ['sample', '样例'],
    ['custom', '自定义'],
    ['results', '结果'],
    ['tools', '高级'],
  ]
  return (
    <section className="cb-runs" ref={root} aria-label="测试面板">
      <div className="r-toolbar">
        <div className="r-tabs">
          {items.map(([id, title]) => (
            <button key={id} aria-pressed={tab === id} onClick={() => visit(id)}>
              {title}
              {id === 'tools' ? (
                <ChevronDown size={13} />
              ) : id === 'results' && job ? (
                <span className={grade(job.verdict)}>
                  {active
                    ? states[job.state]
                    : job.verdict === 'PASS'
                      ? '✓'
                      : job.verdict === 'NO_EXPECTED'
                        ? '·'
                        : job.verdict.slice(0, 4)}
                </span>
              ) : (
                ''
              )}
            </button>
          ))}
          <button
            title="运行历史"
            aria-label="运行历史"
            aria-pressed={tab === 'history'}
            onClick={() => visit('history')}
          >
            <Clock3 size={15} />
          </button>
        </div>
        <div className="r-actions">
          {active ? (
            <button className="r-stop" onClick={stop} disabled={job?.state === 'cancelling'}>
              <Square size={12} fill="currentColor" />
              停止 {job?.done}/{job?.total}
            </button>
          ) : (
            <>
              {props.course && (
                <button disabled={blocked} onClick={course} title="在本站完整自测，不会向外站提交">
                  <CheckCheck size={14} />
                  站内检测
                </button>
              )}
              {(tab === 'custom' || tab === 'sample' || !props.course) && (
                <button
                  className="primary"
                  disabled={blocked}
                  onClick={() => (tab === 'custom' ? runCases(props.cases) : samples())}
                >
                  <Play size={13} />
                  {sending ? '保存中' : tab === 'custom' ? '运行自测' : '运行全部'}
                </button>
              )}
            </>
          )}
        </div>
      </div>
      {(!allowed || error) && (
        <div className={'r-alert' + (error ? ' r-error' : '')} role="status">
          <span>
            {error ||
              (!props.allowRun && props.allowRun !== undefined ? '当前模式已关闭自测。' : status.reason)}
          </span>
          {!error && !allowed && status !== emptyStatus && !props.restricted && props.onPaperPractice && (
            <button
              className="r-link"
              onClick={props.onPaperPractice}
              title="保留当前草稿，打开不用运行代码的练习"
            >
              先做推演题
            </button>
          )}
          <button
            title="重新读取状态"
            aria-label="重新读取状态"
            onClick={() => {
              void check()
              retry((k) => k + 1)
            }}
          >
            <RefreshCw size={13} />
          </button>
          {error && (
            <button aria-label="关闭提示" onClick={() => report('')}>
              <X size={13} />
            </button>
          )}
        </div>
      )}
      <div className="r-body">
        {(tab === 'custom' || tab === 'sample') && (
          <>
            {props.experiment && <p className="r-lab">{props.experiment.instructions}</p>}
            <Cases
              key={tab}
              samples={props.samples}
              cases={props.cases}
              custom={tab === 'custom'}
              index={index}
              setIndex={setIndex}
              append={append}
              onChange={props.onCasesChange}
              disabled={blocked}
              run={runCases}
              onImport={props.allowImport === false ? undefined : () => select('pairs')}
            />
          </>
        )}
        {tab === 'results' &&
          (job ? (
            <Results
              key={job.id}
              props={props}
              run={job}
              index={focus}
              onIndex={setFocus}
              submit={submit}
              append={append}
              blocked={blocked}
              report={report}
              onPrepare={() => select('prepare')}
            />
          ) : (
            <div className="r-empty">
              运行后可在这里对比输出、定位错误。<button onClick={() => visit('history')}>查看历史</button>
            </div>
          ))}
        {tab === 'history' && <History items={rows} open={show} />}
        {tab === 'tools' && tools()}
      </div>
    </section>
  )
}
