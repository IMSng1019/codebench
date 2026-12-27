import { ArrowRight, BookOpen, FileDown, FlaskConical, Play, RefreshCw } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, post } from '../api'
import { distributions, generate, shapes } from './generation'
import type { Generation } from './generation'
import { builds, fileDownload, languages, message, roles } from './logic'
import { CopyText } from './shared'
import type { ReportError, Start } from './shared'
import type {
  Build,
  Comparison,
  Laboratory,
  Role,
  RunOptions,
  RunPanelProps,
  RunStatus,
  RunSummary,
  TestCase,
} from './types'

export const toolNames = {
  settings: '比较规则与构建',
  stress: '自动对拍',
  compare: '两份实现对照',
  property: '检验性质',
  performance: '规模与性能',
  interactive: '本地交互',
  debugger: '断点与单步',
  labs: '教学实验',
  generate: '生成数据',
  pairs: '批量导入',
  regression: '反例与回归',
  template: '模板验证',
  prepare: '准备提交',
}
export type Tool = keyof typeof toolNames
export const lessons: Record<Tool, string> = {
  settings: 'icpc-7',
  stress: 'icpc-6',
  compare: 'icpc-5',
  property: 'icpc-4',
  performance: 'icpc-5',
  interactive: 'icpc-5',
  labs: 'icpc-6',
  generate: 'icpc-5',
  pairs: 'icpc-5',
  regression: 'icpc-6',
  template: 'icpc-8',
  prepare: 'icpc-8',
  debugger: 'icpc-7',
}

export type Preferences = {
  target: string
  build: Build
  compare: Comparison
  checker?: string
  timeMs: number
  budget: number
  auto: boolean
}
export const defaultPreferences: Preferences = {
  target: '',
  build: 'release',
  compare: { mode: 'tokens' },
  timeMs: 2000,
  budget: 60,
  auto: false,
}
const namesByCompare: Record<Comparison['mode'], string> = {
  tokens: '按 token 比较',
  strict: '严格比较',
  lines: '忽略行末空白',
  float: '浮点容差',
  checker: '自定义 checker',
}
const notesByCompare: Record<Comparison['mode'], string> = {
  tokens: '连续空白视为分隔符，逐项精确比较。',
  strict: '只统一换行符。空格、空行、文件末尾换行都参与判断。',
  lines: '统一换行符并忽略每行末尾的空格和制表符，仍保留空行。',
  float: '每项必须是有限十进制数。|实际 − 预期| ≤ max(绝对容差，相对容差 × |预期|)。',
  checker:
    '标准输入第一行给出输入、候选输出、预期输出的字节长度，之后连续给出三段 UTF-8。程序核验格式、合法性及要求的最优性，输出 PASS、WA 或 UNKNOWN。仅前两种有效。',
}

type SelectorProps = {
  props: RunPanelProps
  role?: Role
  label?: string
  value?: string
  onPick: (id: string) => void
}
function Target({ props, role, label, value, onPick }: SelectorProps) {
  const items = props.targets.filter((t) => !role || t.role === role)
  return (
    <label>
      {label ?? (role ? roles[role] : '目标')}
      <select
        aria-label={label ?? (role ? roles[role] : '目标')}
        value={value ?? items[0]?.id ?? ''}
        onChange={(e) => onPick(e.target.value)}
      >
        {!items.length && <option value="">缺少{role ? roles[role] : '目标'}</option>}
        {items.map((t) => (
          <option key={t.id} value={t.id}>
            {t.id} · {languages[t.language]}
          </option>
        ))}
      </select>
    </label>
  )
}

function Numeric({
  label,
  value,
  onChange,
  min = 1,
  max,
}: {
  label: string
  value: number
  onChange: (n: number) => void
  min?: number
  max: number
}) {
  return (
    <label>
      {label}
      <input
        type="number"
        value={Number.isNaN(value) ? '' : value}
        min={min}
        max={max}
        onChange={(e) => onChange(e.target.valueAsNumber)}
      />
    </label>
  )
}

interface SettingsProps {
  props: RunPanelProps
  status: RunStatus
  value: Preferences
  onChange: (next: Preferences) => void
}
export function Settings({ props, value, onChange, status }: SettingsProps) {
  const patch = (update: Partial<Preferences>) => onChange({ ...value, ...update })
  const compare = value.compare
  const target = props.targets.find((t) => t.id === value.target)
  const supported = target && status.environments[target.language]?.supports
  return (
    <div className="r-stack">
      <div className="r-actions">
        <Target
          props={props}
          value={value.target}
          onPick={(target) => patch({ target, build: 'release' })}
        />
        {props.allowDebug !== false && (
          <label>
            构建
            <select value={value.build} onChange={(e) => patch({ build: e.target.value as Build })}>
              {(Object.keys(builds) as Build[]).map((k) => (
                <option value={k} disabled={k !== 'release' && !supported?.includes(k)} key={k}>
                  {builds[k]}
                </option>
              ))}
            </select>
          </label>
        )}
        <label>
          结果
          <select
            value={compare.mode}
            onChange={(e) => patch({ compare: { mode: e.target.value as Comparison['mode'] } })}
          >
            {(Object.keys(namesByCompare) as Comparison['mode'][]).map((k) => (
              <option value={k} key={k}>
                {namesByCompare[k]}
              </option>
            ))}
          </select>
        </label>
      </div>
      {compare.mode === 'float' && (
        <div className="r-actions">
          {(['abs', 'rel'] as const).map((key) => (
            <label key={key}>
              {key === 'abs' ? '绝对' : '相对'}容差
              <input
                type="number"
                min={0}
                max={1}
                step="any"
                value={Number.isNaN(compare[key]) ? '' : (compare[key] ?? 0.000001)}
                onChange={(e) => patch({ compare: { ...compare, [key]: e.target.valueAsNumber } })}
              />
            </label>
          ))}
        </div>
      )}
      {compare.mode === 'checker' && (
        <Target
          props={props}
          role="checker"
          value={value.checker}
          onPick={(checker) => patch({ checker })}
        />
      )}
      <p className="r-muted">{notesByCompare[compare.mode]}</p>
      {value.build !== 'release' && (
        <p>启用 LOCAL、符号信息和断言。诊断开销会改变耗时，请切回竞赛构建复测性能。</p>
      )}
      <div className="r-actions">
        <Numeric
          label="单组时限 ms"
          min={100}
          max={5000}
          value={value.timeMs}
          onChange={(timeMs) => patch({ timeMs })}
        />
        <Numeric
          label="总预算 秒"
          min={5}
          max={180}
          value={value.budget}
          onChange={(budget) => patch({ budget })}
        />
      </div>
      {!props.restricted && (
        <label>
          <input type="checkbox" checked={value.auto} onChange={(e) => patch({ auto: e.target.checked })} />
          仅此工作区，保存后自动运行题面样例（最多 8 组，不会启动对拍）
        </label>
      )}
      <p className="r-muted">仅对本次打开的工作区有效。站内检测、准备提交和性能测试使用固定竞赛构建。</p>
    </div>
  )
}

interface ExperimentProps {
  props: RunPanelProps
  tool: Tool
  settings: Preferences
  submit: Start
  blocked: boolean
  select: (tool: Tool) => void
}
export function Experiment({ props, tool, settings, submit, blocked, select }: ExperimentProps) {
  const [meta, setMeta] = useState<RunOptions>(() => props.experiment?.options ?? { mode: 'cases' })
  const [useCases, setUseCases] = useState(!!props.cases.length)
  const [version, setVersion] = useState('')
  const [otherSource, setOtherSource] = useState(false)
  const [history, setHistory] = useState<RunSummary[]>([])
  const options = { ...meta }
  const samples = useCases ? props.cases : props.samples
  const update = (changes: Partial<RunOptions>) => setMeta({ ...meta, ...changes })
  const roleValue = (role: Role) => props.targets.find((t) => t.role === role)?.id
  const addTarget = (role: 'brute' | 'generator' | 'validator' | 'checker' | 'property' | 'interactor') => {
    const field = role === 'property' ? 'assertion' : role
    return (
      <Target
        key={role}
        props={props}
        role={role}
        value={options[field]}
        onPick={(id) => update({ [field]: id })}
      />
    )
  }
  const needsCases = tool !== 'stress'
  const hasChecker = tool === 'stress' && settings.compare.mode === 'checker'
  const required: Role[] =
    tool === 'stress'
      ? ['generator', 'brute', 'validator', ...(hasChecker ? ['checker' as Role] : [])]
      : tool === 'interactive'
        ? ['interactor']
        : tool === 'property' && meta.property === 'custom'
          ? ['property']
          : []
  const missing = required.filter((role) => !roleValue(role))
  const target = options.target ?? roleValue('main')
  const second = props.targets.find((t) => t.id !== target)?.id
  const versionId = Number(version)
  const compareInvalid =
    tool === 'compare' &&
    (otherSource
      ? !Number.isSafeInteger(versionId) || versionId <= 0
      : !second || target === (meta.other ?? second))
  useEffect(() => {
    if (tool !== 'compare') return
    let visible = true
    void api<{ runs: RunSummary[] }>('/runs/list?problem=' + encodeURIComponent(props.problemId))
      .then((data) => {
        if (visible)
          setHistory(
            data.runs.filter((run, i, all) => all.findIndex((row) => row.snapshot === run.snapshot) === i),
          )
      })
      .catch(() => {})
    return () => {
      visible = false
    }
  }, [tool, props.problemId])
  function run() {
    const base = { timeMs: settings.timeMs, budget: settings.budget, target }
    const compare = settings.compare.mode === 'checker' ? { mode: 'tokens' as const } : settings.compare
    if (tool === 'stress')
      void submit({
        ...base,
        mode: 'stress',
        seed: meta.seed ?? 1,
        rounds: meta.rounds ?? 10,
        build: settings.build,
        generator: meta.generator ?? roleValue('generator'),
        brute: meta.brute ?? roleValue('brute'),
        validator: meta.validator ?? roleValue('validator'),
        compare: settings.compare,
        checker: hasChecker ? (settings.checker ?? roleValue('checker')) : undefined,
      })
    if (tool === 'property')
      void submit({
        ...base,
        mode: 'property',
        cases: samples,
        property: meta.property ?? 'sorted',
        assertion: meta.property === 'custom' ? (meta.assertion ?? roleValue('property')) : undefined,
      })
    if (tool === 'performance') void submit({ ...base, mode: 'performance', cases: samples, compare })
    if (tool === 'interactive')
      void submit({
        ...base,
        mode: 'interactive',
        cases: samples.slice(0, 1),
        protocol: meta.protocol ?? 'lines',
        queries: meta.queries ?? 30,
        interactor: meta.interactor ?? roleValue('interactor'),
      })
    if (tool === 'compare')
      void submit({
        ...base,
        mode: 'compare',
        cases: samples,
        compare,
        other: otherSource ? undefined : (meta.other ?? second),
        otherSnapshot: otherSource ? versionId : undefined,
      })
  }
  return (
    <div className="r-stack">
      {props.experiment && <p>{props.experiment.instructions}</p>}
      <div className="r-actions">
        <Target props={props} role="main" value={target} onPick={(target) => update({ target })} />
        {needsCases && (
          <label>
            输入
            <select
              value={useCases ? 'custom' : 'samples'}
              onChange={(e) => setUseCases(e.target.value === 'custom')}
            >
              <option value="custom">自测 {props.cases.length} 组</option>
              <option value="samples">样例 {props.samples.length} 组</option>
            </select>
          </label>
        )}
        {tool === 'stress' && (
          <>
            {addTarget('generator')}
            {addTarget('validator')}
            {addTarget('brute')}
            <Numeric
              label="种子"
              value={meta.seed ?? 1}
              min={0}
              max={2147483000}
              onChange={(seed) => update({ seed })}
            />
            <Numeric
              label="轮数"
              value={meta.rounds ?? 10}
              max={500}
              onChange={(rounds) => update({ rounds })}
            />
          </>
        )}
        {tool === 'property' && (
          <>
            <label>
              性质
              <select
                value={meta.property ?? 'sorted'}
                onChange={(e) => update({ property: e.target.value as RunOptions['property'] })}
              >
                <option value="sorted">排序非降且不改变计数</option>
                <option value="interval">降温次数与区间端点</option>
                <option value="aba">多测 A B A</option>
                <option value="custom">自定义性质断言</option>
              </select>
            </label>
            {meta.property === 'custom' && addTarget('property')}
          </>
        )}
        {tool === 'compare' && (
          <>
            <label>
              对照
              <select
                value={otherSource ? 'version' : 'target'}
                onChange={(e) => setOtherSource(e.target.value === 'version')}
              >
                <option value="target">同份快照另一目标</option>
                <option value="version">同题另一快照的主解</option>
              </select>
            </label>
            {otherSource ? (
              <label>
                快照编号
                <input
                  type="number"
                  list="cb-recent-runs"
                  value={version}
                  min={1}
                  onChange={(e) => setVersion(e.target.value)}
                />
                <datalist id="cb-recent-runs">
                  {history.map((run) => (
                    <option value={run.snapshot} key={run.id}>
                      v{run.version} · {run.target}
                    </option>
                  ))}
                </datalist>
              </label>
            ) : (
              <Target
                props={props}
                label="另一目标"
                value={meta.other ?? second}
                onPick={(other) => update({ other })}
              />
            )}
          </>
        )}
        {tool === 'interactive' && (
          <>
            {addTarget('interactor')}
            <label>
              协议
              <select
                value={meta.protocol ?? 'lines'}
                onChange={(e) => update({ protocol: e.target.value as RunOptions['protocol'] })}
              >
                <option value="lines">标准输入输出</option>
                <option value="function">C++ 函数 solve / ask</option>
              </select>
            </label>
            <Numeric
              label="最多询问"
              value={meta.queries ?? 30}
              max={256}
              onChange={(queries) => update({ queries })}
            />
          </>
        )}
      </div>
      <div className="r-muted">
        {tool === 'stress' && (
          <>
            生成器读取标准输入中的种子，校验器接受合法数据时返回
            0。使用同一输入运行快慢解，遇到首个差异停止。
            <br />
            {builds[settings.build]} · {namesByCompare[settings.compare.mode]}
          </>
        )}
        {tool === 'compare' && '仅检查两份实现的输出是否一致，不推断哪一份正确。'}
        {tool === 'performance' && (
          <>
            仅竞赛构建。建议准备同种结构、规模逐次翻倍的输入。
            <button className="r-link" onClick={() => select('generate')}>
              按规模生成
            </button>
          </>
        )}
        {tool === 'interactive' &&
          '仅将所选首组输入交给交互器。选手发送 ? 内容，交互器回复一行，最终用 ! 内容结束。每轮刷新。交互器通过返回 0，答案错返回 1，自身异常返回 2，协议错误返回 3。'}
        {tool === 'property' &&
          (meta.property === 'aba'
            ? '准备两组不含 T 的用例，自动比较 A、B 单跑及 A B A 的合并输出。'
            : meta.property === 'interval'
              ? '使用降温题格式，检查计数范围、严格递减、右端点延伸、可行时的整体平移。'
              : meta.property === 'custom'
                ? '断言程序读取输入与输出的字节数，再读取对应的原始数据段。输出 PASS 或 WA。'
                : '首行 n，随后 n 个整数，输出排序后的 n 个整数。')}
      </div>
      {(!target || missing.length > 0) && (
        <p className="r-error">
          请先在文件树配置{[...(!target ? ['主解'] : []), ...missing.map((role) => roles[role])].join('、')}
          。
        </p>
      )}
      <div className="r-actions">
        <button
          className="primary"
          disabled={
            blocked || !target || !!missing.length || (needsCases && !samples.length) || compareInvalid
          }
          onClick={run}
        >
          <Play size={13} />
          开始{toolNames[tool]}
        </button>
        <button onClick={() => select('settings')}>
          单组 {settings.timeMs} ms　总预算 {settings.budget} 秒
        </button>
        <button onClick={() => select('labs')}>
          <FlaskConical size={13} />
          教学副本
        </button>
      </div>
    </div>
  )
}

export function GenerateCases({
  append,
  report,
}: {
  append: (list: TestCase[]) => void
  report: ReportError
}) {
  const [options, setOptions] = useState<Generation>({
    shape: 'array',
    distribution: 'duplicate',
    seed: 1,
    size: 10,
    levels: 3,
  })
  return (
    <div className="r-stack">
      <p className="r-muted">
        {options.shape === 'library'
          ? '每项为负十亿，查询后半段，附按区间长度独立计算的期望。'
          : '仅生成输入，需按题面核对范围。'}
        每一档的规模翻倍。
      </p>
      <div className="r-actions">
        <label>
          格式
          <select
            value={options.shape}
            onChange={(e) =>
              setOptions({ ...options, shape: e.target.value as Generation['shape'], queries: undefined })
            }
          >
            {Object.entries(shapes).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        {options.shape !== 'library' && (
          <>
            <label>
              分布
              <select
                value={options.distribution}
                onChange={(e) =>
                  setOptions({ ...options, distribution: e.target.value as Generation['distribution'] })
                }
              >
                {Object.entries(distributions).map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            <Numeric
              label="种子"
              value={options.seed}
              min={0}
              max={2147483647}
              onChange={(seed) => setOptions({ ...options, seed })}
            />
          </>
        )}
        <Numeric
          label="起始 n"
          value={options.size}
          max={200000}
          onChange={(size) => setOptions({ ...options, size })}
        />
        {['library', 'ranges'].includes(options.shape) && (
          <label>
            查询数
            <input
              type="number"
              placeholder="随规模"
              min={1}
              max={200000}
              value={options.queries ?? ''}
              onChange={(e) =>
                setOptions({ ...options, queries: e.target.value ? e.target.valueAsNumber : undefined })
              }
            />
          </label>
        )}
        <Numeric
          label="档数"
          value={options.levels}
          max={8}
          onChange={(levels) => setOptions({ ...options, levels })}
        />
        <button
          onClick={() =>
            setOptions({ ...options, shape: 'library', levels: 1, size: 200000, queries: 200000 })
          }
        >
          借还记录极限预设
        </button>
        <button
          onClick={() => {
            try {
              report('')
              append(generate(options))
            } catch (e) {
              report(message(e))
            }
          }}
        >
          生成并加入自测
        </button>
      </div>
    </div>
  )
}

export function Laboratories({ props, report }: { props: RunPanelProps; report: ReportError }) {
  type LabList = Record<string, Pick<Laboratory, 'title' | 'instructions'>>
  const [labs, setLabs] = useState<LabList>()
  const [opening, setOpening] = useState(false)
  const open = async (key: string) => {
    setOpening(true)
    try {
      props.onLab?.(await post<Laboratory>('/runs/lesson', { lab: key }), key)
    } catch (e) {
      report(message(e))
    } finally {
      setOpening(false)
    }
  }
  useEffect(() => {
    let active = true
    void api<{ labs: LabList }>('/runs/lesson')
      .then((data) => {
        if (active) setLabs(data.labs)
      })
      .catch((e) => {
        if (active) report(message(e))
      })
    return () => {
      active = false
    }
  }, [])
  return (
    <div className="r-stack">
      <div className="r-row">
        <strong>创建教学副本</strong>
        {props.onLesson && (
          <button className="r-link" onClick={() => props.onLesson?.('icpc-4')}>
            <BookOpen size={13} />
            降温题手算与反例
          </button>
        )}
      </div>
      <p className="r-muted">独立保存教学文件，保留当前解答。降温实验刻意留下一个左端点错误。</p>
      {labs && (
        <div className="r-list">
          {Object.entries(labs).map(([key, lab]) => (
            <button key={key} onClick={() => open(key)} disabled={opening || !props.onLab}>
              <span>
                <strong>{lab.title}</strong>
                <small>{lab.instructions}</small>
              </span>
              <ArrowRight size={15} />
            </button>
          ))}
        </div>
      )}
    </div>
  )
}

export interface Preview {
  snapshot: number
  code: string
  files: string[]
  project: Pick<RunPanelProps, 'files' | 'cases' | 'targets'>
}
interface PrepareProps {
  props: RunPanelProps
  preview?: Preview
  update: (data: Preview) => void
  run?: RunSummary | null
  submit: Start
  report: ReportError
  blocked: boolean
}
export function Prepare({ props, preview, update, run, submit, report, blocked }: PrepareProps) {
  const [working, setWorking] = useState(false)
  const ready =
    preview && run?.snapshot === preview.snapshot && run.mode === 'prepare' && run.verdict === 'PASS'
  const current =
    preview &&
    preview.snapshot === props.snapshotId &&
    preview.project.files === props.files &&
    preview.project.cases === props.cases &&
    preview.project.targets === props.targets
  async function build() {
    setWorking(true)
    try {
      const snapshot = await props.save()
      const info = await post<{ code: string; files: string[] }>('/runs/bundle', { snapshot })
      update({
        ...info,
        snapshot,
        project: { files: props.files, cases: props.cases, targets: props.targets },
      })
    } catch (e) {
      report(message(e))
    } finally {
      setWorking(false)
    }
  }
  return (
    <div className="r-stack">
      <div className="r-row">
        <strong>仅展开主解明确引用的本地头文件</strong>
        <button disabled={working} onClick={build}>
          <RefreshCw size={13} />
          {preview ? '更新预览' : '保存并预览'}
        </button>
      </div>
      <p className="r-muted">
        核对最终文件，清理调试输出与私有信息。干净环境会重新编译并回放有预期的样例、自测和保存的反例。
      </p>
      {preview && (
        <>
          <div>
            快照 #{preview.snapshot} · {preview.files.join(' → ')}{' '}
            {!current && ' · 已有其他版本，请更新预览'}
          </div>
          <pre className="r-code">{preview.code}</pre>
          <div className="r-actions">
            <button
              className="primary"
              disabled={blocked || !current}
              onClick={() =>
                submit(
                  {
                    mode: 'prepare',
                  },
                  preview.snapshot,
                )
              }
            >
              <Play size={13} />
              干净构建复测
            </button>
            {ready && current && (
              <>
                <CopyText label="复制最终文件" value={preview.code} />
                <button
                  onClick={() =>
                    fileDownload(preview.files[0].endsWith('.py') ? 'main.py' : 'main.cpp', preview.code)
                  }
                >
                  <FileDown size={14} />
                  下载
                </button>
              </>
            )}
          </div>
          {!ready && (
            <p className="r-muted">
              请至少提供一组含期望输出的用例。本站复测通过后开放最终文件复制与下载。
            </p>
          )}
        </>
      )}
    </div>
  )
}
