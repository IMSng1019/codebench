import { CircleStop, Play, SkipForward, StepForward, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { post } from '../api'
import { message } from './logic'
import { Block } from './shared'
import type { Jump, ReportError, Start } from './shared'
import type { Pause, RunOptions, RunPanelProps, RunStatus } from './types'

interface DebuggerProps {
  props: RunPanelProps
  blocked: boolean
  submit: Start
  status: RunStatus
}
export function Debugger({ props, blocked, submit, status }: DebuggerProps) {
  const main = props.targets.find((t) => t.role === 'main')
  const files = main?.sources ?? []
  const [name, pick] = useState('')
  const file = files.includes(name) ? name : (main?.entry ?? '')
  const [line, setLine] = useState('1')
  const [points, update] = useState<NonNullable<RunOptions['breakpoints']>>([])
  const [selected, select] = useState(0)
  const cases = [
    ...props.cases,
    ...props.samples.filter((s) => !props.cases.some((c) => c.input === s.input)),
  ]
  const test = cases[selected] ?? { name: '空输入', input: '', expected: null }
  const src = props.files[file]?.split('\n') ?? []
  const n = Number(line)
  const valid = file && Number.isInteger(n) && n > 0 && n <= src.length
  const duplicate = points.some((p) => p.file === file && p.line === n)
  const available = main && status.environments[main.language]?.supports?.includes('observe')
  return (
    <div className="r-stack">
      <div className="r-actions">
        <label>
          文件
          <select value={file} onChange={(e) => pick(e.target.value)}>
            {files.map((f) => (
              <option key={f}>{f}</option>
            ))}
          </select>
        </label>
        <label>
          行号
          <input
            type="number"
            min={1}
            max={src.length}
            value={line}
            onChange={(e) => setLine(e.target.value)}
          />
        </label>
        <button
          disabled={!valid || duplicate || points.length >= 16}
          onClick={() => update([...points, { file, line: n }])}
        >
          <CircleStop size={14} />
          添加断点
        </button>
        {valid && (
          <button className="r-link" onClick={() => props.onJump(file, n, 1)}>
            定位
          </button>
        )}
      </div>
      {valid && (
        <code className="r-line">
          {n}　{src[n - 1].trim() || '空行'}
        </code>
      )}
      {points.length > 0 && (
        <div className="r-actions">
          {points.map((p, i) => (
            <button
              key={p.file + ':' + p.line}
              title="移除断点"
              onClick={() => update(points.filter((_, j) => i !== j))}
            >
              {p.file}:{p.line}
              <X size={13} />
            </button>
          ))}
        </div>
      )}
      <div className="r-actions">
        <label>
          本次输入
          <select value={selected} onChange={(e) => select(Number(e.target.value))}>
            {cases.length === 0 ? (
              <option value="0">空输入</option>
            ) : (
              cases.map((item, i) => (
                <option key={i} value={i}>
                  {item.name}
                </option>
              ))
            )}
          </select>
        </label>
        <button
          className="primary"
          disabled={blocked || !available}
          onClick={() =>
            submit({
              mode: 'debugger',
              build: 'debug',
              target: main?.id,
              cases: [test],
              breakpoints: points,
              budget: 120,
            })
          }
        >
          <Play size={13} />
          启动观察
        </button>
      </div>
      {!available && <p className="r-error">此运行环境尚未通过断点观察自检，请管理员更新隔离入口。</p>}
      <p>
        未设置断点时会在首个可观察位置暂停。最多 30 次暂停，编译和等待共用 120 秒预算。仅能控制当前任务。
      </p>
      {main?.language === 'python3' ? (
        <p className="r-muted">按源码行跟踪主线程，同时展示部分局部标量和调用栈。</p>
      ) : (
        <details>
          <summary>GNU++ 按基本块暂停 · 如何精确停在某处</summary>
          <p>
            可命中的位置取决于编译器生成的代码。连贯的几行可能只有一个可观察入口。需要在指定语句间暂停时，将下列代码放在花括号内。使用标准错误流输出要观察的变量。
          </p>
          <pre>{'#ifdef CODEBENCH_OBSERVE\nstd::cerr << "i=" << i << "\\n";\nCB_BREAK();\n#endif'}</pre>
        </details>
      )}
    </div>
  )
}

interface ObservationProps {
  frame: Pause
  jump: Jump
  active?: string
  current?: boolean
  report?: ReportError
}
export function Observation({ frame, jump, active, current = true, report }: ObservationProps) {
  const [last, setLast] = useState(0)
  const first = frame.stack[0]
  useEffect(() => {
    if (active && current && first && window.innerWidth > 760) jump(first.file, first.line, first.column)
  }, [active, frame.ticket])
  async function action(kind: 'step' | 'continue' | 'finish') {
    if (!active || last === frame.ticket) return
    setLast(frame.ticket)
    try {
      await post('/runs/' + active + '/debug', { action: kind, ticket: frame.ticket })
    } catch (e) {
      setLast(0)
      report?.(message(e))
    }
  }
  return (
    <div className="r-stack">
      {active && (
        <div className="r-row">
          <strong>已暂停 · 第 {frame.ticket} / 30 次</strong>
          <div className="r-actions">
            <button className="primary" disabled={last === frame.ticket} onClick={() => action('step')}>
              <StepForward size={13} />
              单步
            </button>
            <button disabled={last === frame.ticket} onClick={() => action('continue')}>
              <Play size={13} />
              继续到断点
            </button>
            <button disabled={last === frame.ticket} onClick={() => action('finish')}>
              <SkipForward size={13} />
              运行至结束
            </button>
          </div>
        </div>
      )}
      {!current && <p className="r-muted">当前编辑版本已不同，以下显示启动调试时的源码。</p>}
      <div className="r-stack">
        {frame.stack.map((row, i) => (
          <button
            key={i}
            className="r-link r-frame"
            disabled={!current}
            onClick={() => jump(row.file, row.line, row.column)}
          >
            <strong>
              #{i} {row.file}:{row.line}
            </strong>
            <code>
              {row.function}　{row.message}
            </code>
          </button>
        ))}
      </div>
      {Object.keys(frame.values).length > 0 && (
        <div className="r-actions">
          {Object.entries(frame.values).map(([key, value]) => (
            <code key={key}>
              {key} = {value}
            </code>
          ))}
        </div>
      )}
      {frame.log && <Block title="最近的标准错误流" value={frame.log} />}
      {frame.stdout && <Block title="已刷新的标准输出" value={frame.stdout} />}
      {active && <span className="r-muted">等待也计入任务时限。继续前可查看当前源码与局部调用栈。</span>}
    </div>
  )
}
