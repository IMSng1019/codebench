import {
  BookOpen,
  CircleHelp,
  CornerDownRight,
  FilePlus,
  RefreshCcw,
  Save,
  Shrink,
  StepForward,
} from 'lucide-react'
import { useState } from 'react'
import { post } from '../api'
import { Observation } from './Debugger'
import {
  builds,
  chooseFailed,
  grade,
  labels,
  languages,
  message,
  modes,
  pending,
  roles,
  states,
} from './logic'
import { Block, Diagnostics, Status } from './shared'
import type { Jump, ReportError, Start } from './shared'
import type {
  Capture,
  CodeLocation,
  Counterexample,
  Regression,
  Role,
  RunDetails,
  RunOptions,
  RunPanelProps,
  RunSummary,
  TestCase,
} from './types'

export function History({ items, open }: { items: RunSummary[]; open: (id: string) => void }) {
  return (
    <div className="r-list">
      {items.length ? (
        items.map((row) => (
          <button key={row.id} onClick={() => open(row.id)}>
            <span>
              <strong>{modes[row.mode]}</strong>　{row.target} · v{row.version}
            </span>
            <span className="r-muted">{new Date(row.created).toLocaleString('zh-CN')}</span>
            <Status verdict={row.verdict || row.state} />
          </button>
        ))
      ) : (
        <p className="r-muted">本题还没有运行记录。</p>
      )}
    </div>
  )
}

function Metrics({ item }: { item: Capture }) {
  return (
    <span className="r-metrics">
      {item.timeMs != null && <span>{item.timeMs} ms</span>}
      {item.memoryKiB != null && <span>{(item.memoryKiB / 1024).toFixed(1)} MiB</span>}
      {item.truncated && <span className="r-error">显示已截断</span>}
    </span>
  )
}

function Trace({ rows, jump }: { rows: CodeLocation[]; jump: Jump }) {
  const [index, setIndex] = useState(0)
  const [line, setLine] = useState('')
  const selected = rows[index] ?? rows[0]
  const match = rows.findIndex(
    (item, i) => i > index && item.line === Number(line) && item.file === selected.file,
  )
  function move(n: number) {
    const item = rows[n]
    if (!item) return
    setIndex(n)
    jump(item.file, item.line, item.column)
  }
  return (
    <div className="r-stack">
      <div className="r-row">
        <strong>
          执行轨迹 · {index + 1}/{rows.length}
        </strong>
        <span className="r-muted">调试构建的前 256 个基本块，按源码位置回放</span>
      </div>
      <div className="r-actions">
        <button onClick={() => move(0)}>从头</button>
        <button disabled={index === 0} onClick={() => move(index - 1)}>
          上一步
        </button>
        <button disabled={index + 1 >= rows.length} onClick={() => move(index + 1)}>
          <StepForward size={13} />
          下一步
        </button>
        <label>
          定位行 <input value={line} type="number" min={1} onChange={(e) => setLine(e.target.value)} />
        </label>
        <button onClick={() => move(match)} disabled={match < 0}>
          跳到下次经过
        </button>
      </div>
      <button className="r-link" onClick={() => move(index)}>
        {selected.file}:{selected.line}　{selected.function}
      </button>
    </div>
  )
}

function Pair({ item, expected }: { item: Capture; expected?: string | null }) {
  const [whitespace, setWhitespace] = useState(false)
  const show = (s: string) =>
    whitespace ? s.replace(/ /g, '·').replace(/\t/g, '⇥').replace(/\r\n?/g, '\n').replace(/\n/g, '↵\n') : s
  return (
    <>
      {item.diff && (
        <div className="r-row">
          <span className="r-error">
            首处差异{item.diff.token ? ' · 第 ' + item.diff.token + ' 个 token' : ''} · 实际第{' '}
            {item.diff.actual.line} 行 {item.diff.actual.column} 列 （预期 {item.diff.expected.character}
            ，实际 {item.diff.actual.character}）
          </span>
          <label>
            <input type="checkbox" checked={whitespace} onChange={(e) => setWhitespace(e.target.checked)} />
            显示空白
          </label>
        </div>
      )}
      <div className="r-grid">
        <Block
          title="预期输出"
          value={show(expected ?? '')}
          empty={expected == null ? '未提供' : '空输出'}
          copy={!whitespace && expected != null}
          mark={whitespace ? undefined : item.diff?.expected}
        />
        <Block
          title="实际输出"
          value={show(item.stdout ?? '')}
          copy={!whitespace}
          mark={whitespace ? undefined : item.diff?.actual}
        />
      </div>
      {item.diff && (item.truncated || item.stdout.length > 65536 || (expected?.length ?? 0) > 65536) && (
        <div className="r-grid">
          <Block title="首处差异附近 · 预期" value={item.diff.expected.excerpt} copy={false} />
          <Block title="首处差异附近 · 实际" value={item.diff.actual.excerpt} copy={false} />
        </div>
      )}
    </>
  )
}

interface Props {
  props: RunPanelProps
  run: RunDetails
  index: number
  onIndex: (i: number) => void
  submit: Start
  blocked: boolean
  append: (cases: TestCase[]) => void
  report: ReportError
  onPrepare: () => void
}
function Evidence({ ce, config }: { ce: Counterexample; config: Props }) {
  const { props, run, blocked, submit, report, append } = config
  const [verified, setVerified] = useState(false)
  const [saved, setSaved] = useState<Regression>()
  const [note, setNote] = useState('')
  const [format, setFormat] = useState<RunOptions['format']>(
    props.experiment?.options.format ?? run.config.format ?? 'lines',
  )
  const [working, setWorking] = useState(false)
  const snapshot = { mode: 'shrink', source: run.id, target: run.target, format, budget: 120 } as const
  async function save() {
    setWorking(true)
    try {
      const row = await post<Regression>('/runs/' + run.id + '/save', {
        confirmed: verified,
        notes: note,
        name: '反例 · v' + run.version,
      })
      setSaved(row)
    } catch (e) {
      report(message(e))
    } finally {
      setWorking(false)
    }
  }
  return (
    <div className="r-stack">
      <div className="r-row">
        <strong>
          差异证据 · {ce.seed != null ? '种子 ' + ce.seed : '缩减后'} · v{run.version}
        </strong>
        <span className="r-muted">{ce.validated ? '输入校验器已接受' : '未校验'}，请手算核对慢解</span>
      </div>
      <Block title="实际输入" value={ce.input} />
      <Pair item={ce.fast} expected={ce.slow.stdout} />
      <div className="r-row">
        <span>
          快解 <Status verdict={ce.fast.verdict} /> <Metrics item={ce.fast} />
        </span>
        <span>
          慢解 <Metrics item={ce.slow} />
        </span>
      </div>
      {ce.generatorStderr && <Block title="生成器标准错误" value={ce.generatorStderr} />}
      {ce.slow.stderr && <Block title="慢解标准错误" value={ce.slow.stderr} />}
      {ce.fast.stderr && <Block title="快解标准错误" value={ce.fast.stderr} />}
      <Diagnostics items={ce.fast.locations} onJump={props.onJump} />
      <div className="r-actions">
        <button
          onClick={() =>
            append([{ name: '反例 · v' + run.version, input: ce.input, expected: ce.slow.stdout }])
          }
        >
          加入自测并手动缩减
        </button>
        {props.onAsk && !props.restricted && (
          <button
            onClick={() =>
              props.onAsk?.({
                kind: 'run',
                runId: run.id,
                label: '对拍差异 · v' + run.version,
                text: JSON.stringify({
                  observed: '自测输出不一致，慢解未必正确',
                  seed: ce.seed,
                  input: ce.input,
                  fast: ce.fast.stdout,
                  slow: ce.slow.stdout,
                }).slice(0, 30000),
              })
            }
          >
            <CircleHelp size={13} />请 AI 老师分析
          </button>
        )}
        <select
          aria-label="缩减输入结构"
          value={format}
          onChange={(e) => setFormat(e.target.value as RunOptions['format'])}
        >
          <option value="ranges">区间查询 n q</option>
          <option value="array">数组 n</option>
          <option value="groups">首行组数 T，每组一行</option>
          <option value="lines">按行删减</option>
        </select>
        <button onClick={() => submit(snapshot, run.snapshot)} disabled={blocked}>
          <Shrink size={14} />
          按原版本缩减
        </button>
      </div>
      {run.result.reductions != null && (
        <span className="r-muted">已接受 {run.result.reductions} 次有效缩减，保留原件。</span>
      )}
      <div className="r-actions">
        {saved ? (
          <span>已保存回归 · {saved.name}</span>
        ) : (
          <>
            <label>
              <input type="checkbox" checked={verified} onChange={(e) => setVerified(e.target.checked)} />
              我已核对输入与慢解
            </label>
            <input
              placeholder="记录核对过程（可选）"
              maxLength={250}
              value={note}
              onChange={(e) => setNote(e.target.value)}
            />
            <button onClick={save} disabled={!verified || working}>
              <Save size={14} />
              保存回归
            </button>
          </>
        )}
        <button
          disabled={blocked}
          onClick={() => submit({ mode: 'replay', source: run.id, target: run.target })}
        >
          <RefreshCcw size={13} />
          新旧版本重放
        </button>
      </div>
    </div>
  )
}

function CaseView({ item, source, config }: { item: Capture; source?: TestCase; config: Props }) {
  const { props, run, index } = config
  const hidden = props.restricted === 'independent' && run.mode === 'course'
  const baseline = run.mode === 'compare' ? item.other?.stdout : source?.expected
  const ask = props.onAsk
  return (
    <div className="r-stack">
      <div className="r-row">
        <div className="r-actions">
          <Status verdict={item.verdict} />
          <Metrics item={item} />
          {item.message && <span>{item.message}</span>}
        </div>
        {!hidden && (
          <div className="r-actions">
            {item.stdout !== undefined && (
              <button
                className="r-link"
                onClick={() => {
                  const path = window.prompt(
                    '将标准输出保存为新文件',
                    'cases/result-' + run.version + '-' + (index + 1) + '.out',
                  )
                  if (path) props.onAddFile(path, item.stdout)
                }}
              >
                <FilePlus size={13} />
                {item.truncated ? '另存截断片段' : '另存输出'}
              </button>
            )}
            {!props.restricted && ask && (
              <button
                className="r-link"
                onClick={() =>
                  ask({
                    kind: 'run',
                    runId: run.id,
                    label: (item.name ?? '用例') + ' · v' + run.version,
                    text: JSON.stringify({
                      observed: '本站自测',
                      input: source?.input,
                      expected: baseline,
                      actual: item.stdout,
                      stderr: item.stderr,
                      verdict: item.verdict,
                      truncated: item.truncated,
                    }).slice(0, 30000),
                  })
                }
              >
                <CircleHelp size={14} />问 AI 老师
              </button>
            )}
          </div>
        )}
      </div>
      {hidden ? (
        <p className="r-muted">独立检测中只展示每组结果，交卷后可复盘。</p>
      ) : (
        <>
          {item.transcript ? (
            <div className="r-dialogue">
              {item.transcript.map((entry, i) => (
                <div key={i} className={entry.from}>
                  <span>
                    {entry.ms} ms · {entry.from === 'main' ? '选手' : '交互器'}
                  </span>
                  <code>{entry.text}</code>
                </div>
              ))}
            </div>
          ) : (
            <Pair item={item} expected={baseline} />
          )}
          {source?.explanation && <p className="r-muted">{source.explanation}</p>}
          {source && (
            <details>
              <summary>本组输入</summary>
              <Block title="输入" value={source.input} />
            </details>
          )}
          {item.other && run.mode === 'replay' && (
            <div className="r-stack">
              <div>
                原版本 <Status verdict={item.other.verdict} /> <Metrics item={item.other} />
              </div>
              <Block title="原版本输出" value={item.other.stdout} />
            </div>
          )}
          {item.stderr && <Block title="标准错误" value={item.stderr} />}
          {item.checker && (
            <>
              <p className="r-muted">本组按独立检查器的结论判断。多解题可以与参考输出不同。</p>
              <Block title="检查器结论" value={item.checker.stdout + (item.checker.stderr || '')} />
            </>
          )}
          {item.interactor?.stderr && <Block title="交互器标准错误" value={item.interactor.stderr} />}
          {item.diagnostic && (
            <details>
              <summary>
                仅作排查 · 关闭输出缓冲后 {labels[item.diagnostic.verdict] ?? item.diagnostic.verdict}
              </summary>
              <p>对照试验仅用于定位刷新问题，不改变原运行成绩。</p>
              {item.diagnostic.transcript.map((entry, i) => (
                <div key={i}>
                  {entry.from === 'main' ? '选手' : '交互器'} <code>{entry.text}</code>
                </div>
              ))}
            </details>
          )}
          {item.stops?.map((frame) => (
            <details key={frame.ticket}>
              <summary>
                观察点 {frame.ticket} · {frame.stack[0]?.file}:{frame.stack[0]?.line}
              </summary>
              <Observation frame={frame} jump={props.onJump} />
            </details>
          ))}
          {item.related && <Block title="变换后的输出" value={item.related.stdout} />}
          <Diagnostics items={item.locations} onJump={props.onJump} />
          {!!item.trace?.length && <Trace rows={item.trace} jump={props.onJump} />}
        </>
      )}
    </div>
  )
}

export function Results(config: Props) {
  const { props, run, index, onIndex, blocked, submit } = config
  const result = run.result
  if (pending(run)) {
    if (run.result.pause && run.state === 'running')
      return (
        <Observation
          frame={run.result.pause}
          jump={props.onJump}
          active={run.id}
          current={run.snapshot === props.snapshotId}
          report={config.report}
        />
      )
    return (
      <div className="r-task" role="status">
        <div className="r-row">
          <span>
            {modes[run.mode]}　v{run.version} · {states[run.state]}
          </span>
          <strong>
            {run.done} / {run.total}
          </strong>
        </div>
        <progress value={run.state === 'running' ? run.done : undefined} max={run.total || 1} />
      </div>
    )
  }
  const tests = result.cases ?? [],
    active = tests[index] ?? tests[0],
    cases = run.config.cases ?? []
  const failed = chooseFailed(run)
  const canRerun =
    !props.restricted && ['course', 'cases', 'prepare', 'template', 'performance'].includes(run.mode)
  const showSource = run.mode !== 'property' || run.config.property !== 'aba'
  const source = showSource ? cases[index] : undefined
  const failedCompile = result.compiled?.some((c) => c.verdict !== 'OK')
  const checkLabel = run.config.compare?.mode
  const unverified = tests.filter((row) => row.verdict === 'NO_EXPECTED').length
  const measured = ['cases', 'course', 'prepare', 'template', 'replay'].includes(run.mode)
  return (
    <div className="r-stack">
      <div className="r-row">
        <span className="r-actions">
          <Status verdict={run.verdict} />
          <strong>
            {modes[run.mode]} · v{run.version}
          </strong>
          {measured && tests.length > 0 && (
            <span>
              {tests.length === unverified
                ? '仅运行 ' + unverified + ' 组，未判对错'
                : result.passed +
                  '/' +
                  (tests.length - unverified) +
                  ' 通过' +
                  (unverified ? ' · 仅运行 ' + unverified : '')}
            </span>
          )}
          {!measured && (
            <span>
              {run.done}/{run.total} 组
            </span>
          )}
          {props.snapshotId !== run.snapshot && <span className="r-muted">历史版本</span>}
        </span>
        {canRerun && failed.length > 0 && (
          <button
            disabled={blocked}
            onClick={() =>
              submit({
                mode: 'cases',
                target: run.mode === 'cases' ? run.target : undefined,
                build: run.build,
                cases: failed,
                compare: run.config.compare,
              })
            }
          >
            <RefreshCcw size={13} />
            仅重测失败项
          </button>
        )}
        {run.mode === 'prepare' && <button onClick={config.onPrepare}>查看最终文件</button>}
      </div>
      {run.message && (!measured || run.state !== 'finished' || !active) && (
        <p className="r-muted">{run.message}</p>
      )}
      {!!result.groups?.length && (
        <div className="r-actions">
          {result.groups.map((group) => (
            <span key={group.name}>
              {group.name} · {group.score}/{group.points} 分
            </span>
          ))}
        </div>
      )}
      {result.counterexample && <Evidence ce={result.counterexample} config={config} />}
      {result.tool && (
        <div className="r-stack">
          <strong>
            {roles[result.role as Role] ?? '输入'} · {labels[result.tool.verdict] ?? result.tool.verdict}{' '}
            {result.seed != null ? ' · 种子 ' + result.seed : ''}
          </strong>
          {result.tool.stderr && <Block title="错误信息" value={result.tool.stderr} />}
          {result.tool.stdout && <Block title="工具输出" value={result.tool.stdout} />}
          <Diagnostics onJump={props.onJump} items={result.tool.locations} />
        </div>
      )}
      {run.mode === 'performance' && tests.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>规模</th>
              <th>进程耗时</th>
              <th>峰值内存</th>
            </tr>
          </thead>
          <tbody>
            {tests.map((row, i) => (
              <tr key={i}>
                <td>{row.name}</td>
                <td>{row.timeMs ?? '—'} ms</td>
                <td>{row.memoryKiB ?? '—'} KiB</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {active && (
        <>
          {tests.length > 1 && (
            <div className="r-actions scroll">
              {tests.map((row, i) => (
                <button
                  key={i}
                  className={'r-chip ' + grade(row.verdict)}
                  aria-pressed={i === index}
                  onClick={() => onIndex(i)}
                >
                  {row.name || '用例 ' + (i + 1)} · {labels[row.verdict] ?? row.verdict}
                </button>
              ))}
            </div>
          )}
          <CaseView key={index} item={active} source={source} config={config} />
        </>
      )}
      {!!result.compiled?.length && (
        <details open={!!failedCompile}>
          <summary>
            编译信息与环境 · {builds[run.build]}
            {checkLabel ? ' · ' + checkLabel : ''}
          </summary>
          {result.compiled.map((row, i) => (
            <div className="r-stack" key={i}>
              <div className="r-actions">
                <CornerDownRight size={14} />
                <strong>{row.id}</strong> {languages[row.language]} · {row.version}
                <span>
                  {row.cacheHit ? '命中本人编译缓存' : row.timeMs != null ? row.timeMs + ' ms' : '未完成'}
                </span>
                <Status verdict={row.verdict} />
                {row.stderr && !props.restricted && props.onAsk && (
                  <button
                    onClick={() =>
                      props.onAsk?.({
                        kind: 'run',
                        runId: run.id,
                        label: '编译诊断 · ' + row.id,
                        text: row.stderr.slice(0, 30000),
                      })
                    }
                  >
                    请 AI 老师解释
                  </button>
                )}
              </div>
              <Diagnostics items={row.locations} onJump={props.onJump} />
              {row.stderr && <Block title="编译器输出" value={row.stderr} />}
            </div>
          ))}
        </details>
      )}
      {!props.restricted && props.onLesson && grade(run.verdict) === 'fail' && (
        <div>
          <button className="r-link" onClick={() => props.onLesson?.('icpc-7')}>
            <BookOpen size={14} />
            按错误类型排查
          </button>
        </div>
      )}
    </div>
  )
}
