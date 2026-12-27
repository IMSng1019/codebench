import { CopyPlus, FileInput, Play, Plus, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { post } from '../api'
import { caseName, companion, message, pairedFiles, publicCase } from './logic'
import { Block } from './shared'
import type { ReportError } from './shared'
import type { TestCase } from './types'

interface Props {
  samples: TestCase[]
  cases: TestCase[]
  custom: boolean
  index: number
  setIndex: (i: number) => void
  run: (list: TestCase[]) => void
  append: (list: TestCase[]) => void
  onChange: (list: TestCase[]) => void
  disabled: boolean
  onImport?: () => void
}

function CaseText({
  value,
  change,
  output = false,
}: {
  value: string
  change: (value: string) => void
  output?: boolean
}) {
  const [edit, editing] = useState(false)
  const large = value.length > 65536
  const title = output ? '预期输出' : '标准输入'
  if (large && !edit)
    return (
      <div className="r-stack">
        <Block title={title} value={value} />
        <button onClick={() => editing(true)}>编辑完整{title}</button>
      </div>
    )
  return (
    <div className="r-stack">
      {!output && <span className="r-muted">标准输入</span>}
      <textarea
        spellCheck={false}
        value={value}
        aria-label={title}
        placeholder={output ? '留空表示预期无输出' : '支持多行输入，保留空格与换行'}
        onChange={(e) => change(e.target.value)}
      />
      {large && <button onClick={() => editing(false)}>收起全文</button>}
    </div>
  )
}

export function Cases(p: Props) {
  const [checked, setChecked] = useState<number[]>([])
  const list = p.custom ? p.cases : p.samples
  const i = Math.min(p.index, Math.max(0, list.length - 1))
  const current = list[i]
  const patch = (data: Partial<TestCase>) =>
    p.onChange(list.map((r, n) => (n === i ? { ...r, ...data } : r)))
  const add = () => p.append([{ name: '自测 ' + (p.cases.length + 1), input: '', expected: null }])
  const selected = list.filter((_, index) => checked.includes(index))
  const remove = () => {
    if (!window.confirm('从自测中删除「' + caseName(current, i) + '」？')) return
    p.onChange(list.filter((_, j) => i !== j))
    setChecked([])
    p.setIndex(Math.max(0, i - 1))
  }
  return (
    <>
      <div className="r-row">
        <div className="r-actions scroll">
          {list.map((item, n) => (
            <button
              className="r-chip"
              aria-pressed={n === i}
              key={n}
              title={caseName(item, n)}
              onClick={() => p.setIndex(n)}
            >
              {p.custom ? caseName(item, n) : '样例 ' + (n + 1)}
            </button>
          ))}
          {p.custom && (
            <button className="r-link" onClick={add}>
              <Plus size={14} />
              新建
            </button>
          )}
        </div>
        <div className="r-actions">
          {p.custom && p.onImport && (
            <button className="r-link" onClick={p.onImport}>
              <FileInput size={14} />
              导入
            </button>
          )}
          {!p.custom && current && (
            <button className="r-link" onClick={() => p.append([publicCase(current)])}>
              <CopyPlus size={14} />
              加入自测
            </button>
          )}
          {current && (
            <button onClick={() => p.run([current])} disabled={p.disabled}>
              <Play size={13} />
              运行这组
            </button>
          )}
        </div>
      </div>
      {current ? (
        p.custom ? (
          <div className="r-stack">
            <div className="r-grid">
              <CaseText key={'input-' + i} value={current.input} change={(input) => patch({ input })} />
              <div className="r-stack">
                <label className="r-inline">
                  <input
                    type="checkbox"
                    checked={current.expected != null}
                    onChange={(e) => patch({ expected: e.target.checked ? '' : null })}
                  />
                  核对预期输出
                </label>
                {current.expected != null ? (
                  <CaseText
                    key={'expected-' + i}
                    output
                    value={current.expected}
                    change={(expected) => patch({ expected })}
                  />
                ) : (
                  <span className="r-muted">未提供预期，仅查看运行输出。</span>
                )}
              </div>
            </div>
            <div className="r-row">
              <label>
                名称{' '}
                <input
                  value={current.name}
                  maxLength={60}
                  onChange={(e) => patch({ name: e.target.value })}
                />
              </label>
              <button onClick={remove}>
                <Trash2 size={13} />
                删除这组
              </button>
            </div>
            <details>
              <summary>
                子任务计分{current.group ? ' · ' + current.group + ' ' + current.points + ' 分' : ''}
              </summary>
              <GroupForm
                key={i + '-' + current.group + '-' + current.points}
                current={current}
                patch={patch}
              />
            </details>
          </div>
        ) : (
          <>
            <div className="r-grid">
              <Block title="标准输入" value={current.input} />
              <Block
                title="预期输出"
                value={current.expected ?? ''}
                empty={current.expected == null ? '未提供' : '空输出'}
              />
            </div>
            {current.explanation && <div className="r-muted">{current.explanation}</div>}
          </>
        )
      ) : (
        <div className="r-empty">
          <span>
            {p.custom ? '输入一组数据，或从题面加入样例。' : '此题尚无样例，可以使用自定义输入。'}
          </span>
          <button onClick={add}>
            <Plus size={14} />
            自定义输入
          </button>
        </div>
      )}
      {list.length > 1 && (
        <details>
          <summary>
            批量选择 · {selected.length}/{list.length}
          </summary>
          <div className="r-actions">
            {list.map((test, n) => (
              <label key={n}>
                <input
                  type="checkbox"
                  checked={checked.includes(n)}
                  onChange={(e) =>
                    setChecked(e.target.checked ? [...checked, n] : checked.filter((x) => x !== n))
                  }
                />
                {caseName(test, n)}
              </label>
            ))}
            <button disabled={p.disabled || !selected.length} onClick={() => p.run(selected)}>
              运行所选
            </button>
            {!p.custom && <button onClick={() => p.append(list.map(publicCase))}>全部加入自测</button>}
          </div>
        </details>
      )}
    </>
  )
}

function GroupForm({ current, patch }: { current: TestCase; patch: (data: Partial<TestCase>) => void }) {
  const [name, setName] = useState(current.group ?? '')
  const [points, setPoints] = useState(String(current.points ?? 10))
  const amount = Number(points)
  return (
    <>
      <p className="r-muted">同组用例全部通过才得分。请给同一组填写相同总分。</p>
      <div className="r-actions">
        <label>
          分组 <input value={name} maxLength={24} onChange={(e) => setName(e.target.value)} />
        </label>
        <label>
          总分{' '}
          <input
            type="number"
            min={0}
            max={10000}
            value={points}
            onChange={(e) => setPoints(e.target.value)}
          />
        </label>
        <button
          disabled={
            current.expected == null ||
            !name.trim() ||
            !points ||
            !Number.isInteger(amount) ||
            amount < 0 ||
            amount > 10000
          }
          onClick={() => patch({ group: name.trim(), points: amount })}
        >
          设置分组
        </button>
        {current.group && (
          <button onClick={() => patch({ group: undefined, points: undefined })}>取消计分</button>
        )}
      </div>
    </>
  )
}

interface PairProps {
  files: Record<string, string>
  append: (list: TestCase[]) => void
  report: ReportError
}
export function ImportCases({ files, append, report }: PairProps) {
  const [candidate, setCandidate] = useState<TestCase[]>([])
  const [content, setContent] = useState('')
  const [options, setOptions] = useState<Record<string, string>>({})
  const [map, setMap] = useState<Record<number, string>>({})
  const [waiting, setWaiting] = useState(false)

  async function preview(rows: Record<string, string>) {
    const pairs = Object.fromEntries(Object.entries(rows).filter(([k]) => /\.(in|ans|out)$/i.test(k)))
    if (!Object.keys(pairs).some((k) => /\.in$/i.test(k))) throw Error('没有找到 .in 输入文件。')
    const result = await post<{ cases: TestCase[] }>('/runs/pairs', { files: pairs })
    setOptions(pairs)
    setCandidate(result.cases)
    setMap(Object.fromEntries(result.cases.map((c, i) => [i, pairedFiles(pairs, c.name + '.in')])))
  }
  function fromJson(value: string) {
    setCandidate(companion(value))
    setOptions({})
    setMap({})
  }
  async function load(source: FileList | null) {
    if (!source?.length) return
    setWaiting(true)
    report('')
    setCandidate([])
    try {
      const list = Array.from(source)
      if (list.length > 192 || list.reduce((n, file) => n + file.size, 0) > 12 * 1024 * 1024)
        throw Error('限 192 个文件，合计 12 MiB。')
      const read = async (file: File) =>
        new TextDecoder('utf-8', { fatal: true }).decode(await file.arrayBuffer())
      if (list.length === 1 && /\.json$/i.test(list[0].name)) {
        fromJson(await read(list[0]))
        return
      }
      const rows: Record<string, string> = {}
      for (const file of list) {
        const key = file.webkitRelativePath || file.name
        if (!/\.(in|ans|out)$/i.test(key))
          throw Error('请仅选择 .in、.ans、.out 文件，或单独选择一个 JSON。')
        if (Object.hasOwn(rows, key)) throw Error('文件重复，请先重命名。')
        rows[key] = await read(file)
      }
      await preview(rows)
    } catch (e) {
      report(message(e))
    } finally {
      setWaiting(false)
    }
  }
  const answers = Object.keys(options).filter((k) => /\.(out|ans)$/i.test(k))
  return (
    <div className="r-stack">
      <div className="r-row">
        <strong>导入本人有权使用的样例</strong>
        <button
          disabled={waiting}
          onClick={() => {
            report('')
            void preview(files).catch((e) => report(message(e)))
          }}
        >
          扫描工作区
        </button>
      </div>
      <label>
        本地测试数据{' '}
        <input
          type="file"
          multiple
          accept=".in,.ans,.out,.json"
          disabled={waiting}
          onChange={(e) => {
            void load(e.target.files)
            e.target.value = ''
          }}
        />
      </label>
      <p className="r-muted">同名 .ans 优先，找不到时配对 .out。按 1、2、10 的顺序预览，可逐组改配。</p>
      <details>
        <summary>粘贴 Competitive Companion 格式</summary>
        <textarea
          spellCheck={false}
          aria-label="Competitive Companion JSON"
          value={content}
          placeholder='{"tests":[{"input":"...","output":"..."}]}'
          onChange={(e) => setContent(e.target.value)}
        />
        <button
          onClick={() => {
            report('')
            try {
              fromJson(content)
            } catch (e) {
              setCandidate([])
              report(message(e))
            }
          }}
        >
          预览样例
        </button>
        <p className="r-muted">仅读取 tests 中的输入和输出，不访问来源链接。</p>
      </details>
      {candidate.length > 0 && (
        <>
          {candidate.map((item, i) => (
            <div key={i} className="r-row">
              <details>
                <summary>{item.name}</summary>
                <Block title="输入" value={item.input} />
                {item.expected != null && <Block title="期望" value={item.expected} />}
              </details>
              {Object.keys(options).length > 0 ? (
                <select
                  value={map[i]}
                  aria-label={item.name + ' 的输出'}
                  onChange={(e) => {
                    setMap({ ...map, [i]: e.target.value })
                    setCandidate(
                      candidate.map((c, n) =>
                        n === i ? { ...c, expected: options[e.target.value] ?? null } : c,
                      ),
                    )
                  }}
                >
                  <option value="">无预期</option>
                  {answers.map((k) => (
                    <option key={k} value={k}>
                      {k}
                      {options[k] === '' ? '（空输出）' : ''}
                    </option>
                  ))}
                </select>
              ) : (
                <span className="r-muted">
                  {item.expected == null ? '无预期' : item.expected === '' ? '空输出' : '已有预期'}
                </span>
              )}
            </div>
          ))}
          <button className="primary" onClick={() => append(candidate)}>
            确认追加 {candidate.length} 组
          </button>
        </>
      )}
    </div>
  )
}
