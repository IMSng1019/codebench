import { ArchiveRestore, ArrowUpRight, Check, ClipboardList, Play, Printer, Trash2 } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { api, post } from '../api'
import { message } from './logic'
import { Block, Status } from './shared'
import type { ReportError, Start } from './shared'
import type { Counterexample, Regression, RunPanelProps, RunTarget, Suite, TestCase } from './types'

interface Props {
  props: RunPanelProps
  append: (cases: TestCase[]) => void
  blocked: boolean
  submit: Start
  show: (id: string) => void
  report: ReportError
}
type RegressionItem = Omit<Regression, 'input' | 'expected'>
type SuiteItem = Omit<Suite, 'cases' | 'example'> & { caseCount: number; example: RunTarget }

function Pages({ page, total, onPage }: { page: number; total: number; onPage: (p: number) => void }) {
  if (total <= 16) return null
  return (
    <div className="r-row">
      <button disabled={page <= 1} onClick={() => onPage(page - 1)}>
        上一页
      </button>
      <span className="r-muted">
        第 {page} / {Math.ceil(total / 16)} 页
      </span>
      <button disabled={page * 16 >= total} onClick={() => onPage(page + 1)}>
        下一页
      </button>
    </div>
  )
}

function Archive({ record, report }: { record: RegressionItem; report: ReportError }) {
  const [history, receive] = useState<Counterexample & { original: string; version: number }>()
  return (
    <details
      onToggle={(e) => {
        if (e.currentTarget.open && !history)
          void api<{ archive: Counterexample & { original: string; version: number } }>(
            '/runs/regressions/' + record.id + '/archive',
          )
            .then((data) => receive(data.archive))
            .catch((e) => report(message(e)))
      }}
    >
      <summary>导入的运行档案 · 只读，未在当前站点复验</summary>
      {history && (
        <>
          <p className="r-muted">
            版本 {history.version} · {history.seed == null ? '未记录种子' : '种子 ' + history.seed}
          </p>
          {history.original && <Block title="初始输入" value={history.original} />}
          <div className="r-grid">
            <Block title="原快解输出" value={history.fast.stdout} />
            <Block title="原慢解输出" value={history.slow.stdout} />
          </div>
          {history.fast.stderr && <Block title="原快解诊断" value={history.fast.stderr} />}
          {history.slow.stderr && <Block title="原慢解诊断" value={history.slow.stderr} />}
        </>
      )}
    </details>
  )
}

export function Regressions({ props, append, blocked, submit, show, report }: Props) {
  const [rows, setRows] = useState<RegressionItem[]>([])
  const [selected, toggle] = useState<string[]>([])
  const [detail, setDetail] = useState<{ id: string; record: TestCase }>()
  const [page, setPage] = useState(1)
  const [count, setCount] = useState(0)
  const [busy, setBusy] = useState(false)
  const generation = useRef(0)

  useEffect(() => {
    const current = ++generation.current
    setDetail(undefined)
    toggle([])
    setRows([])
    setBusy(false)
    void api<{ regressions: RegressionItem[]; count: number }>(
      '/runs/regressions?page=' + page + '&problem=' + encodeURIComponent(props.problemId),
    )
      .then((data) => {
        if (current === generation.current) {
          setRows(data.regressions)
          setCount(data.count)
        }
      })
      .catch((e) => {
        if (current === generation.current) report(message(e))
      })
    return () => {
      generation.current++
    }
  }, [props.problemId, page])

  async function read(ids: string[], next: (cases: TestCase[]) => void) {
    const current = generation.current
    setBusy(true)
    try {
      const result = await post<{ cases: TestCase[] }>('/runs/regressions/cases', {
        ids,
        problem: props.problemId,
      })
      if (current === generation.current) next(result.cases)
    } catch (e) {
      if (current === generation.current) report(message(e))
    } finally {
      if (current === generation.current) setBusy(false)
    }
  }
  const ids = selected.length ? selected : rows.map((item) => item.id)
  return (
    <div className="r-stack">
      <div className="r-row">
        <strong>本题反例 · {count} 组</strong>
        <div className="r-actions">
          <button
            disabled={blocked || busy || !ids.length}
            onClick={() => read(ids, (cases) => void submit({ mode: 'cases', cases }))}
          >
            <Play size={13} />
            {selected.length ? '重放所选' : '重放本页'}
          </button>
          <button disabled={busy || !ids.length} onClick={() => read(ids, append)}>
            {selected.length ? '所选加入自测' : '本页加入自测'}
          </button>
        </div>
      </div>
      {!count && <p className="r-muted">在对拍差异中核对原始输入与慢解，再保存一组反例。</p>}
      {rows.map((row) => (
        <article key={row.id} className="r-suite">
          <div className="r-row">
            <label>
              <input
                type="checkbox"
                checked={selected.includes(row.id)}
                onChange={(e) =>
                  toggle(e.target.checked ? [...selected, row.id] : selected.filter((id) => id !== row.id))
                }
              />
              {row.name}
            </label>
            <span>
              {row.provenance.seed != null ? '种子 ' + row.provenance.seed + ' · ' : ''}
              {row.repaired ? '已验证修复' : '待重放'}
            </span>
            <button
              disabled={busy}
              onClick={() =>
                detail?.id === row.id
                  ? setDetail(undefined)
                  : read([row.id], (cases) => setDetail({ id: row.id, record: cases[0] }))
              }
            >
              {detail?.id === row.id ? '收起数据' : '查看数据'}
            </button>
          </div>
          {detail?.id === row.id && (
            <>
              <div className="r-grid">
                <Block title="原始输入" value={detail.record.input} />
                <Block title="核对后的预期" value={detail.record.expected ?? ''} />
              </div>
              {row.notes && <p>{row.notes}</p>}
              {row.archived && !row.source && <Archive record={row} report={report} />}
            </>
          )}
          <div className="r-actions">
            {row.source && (
              <>
                <button onClick={() => show(row.source!)}>
                  原始证据
                  <ArrowUpRight size={13} />
                </button>
                <button disabled={blocked} onClick={() => submit({ mode: 'replay', source: row.source! })}>
                  <ArchiveRestore size={13} />
                  新旧版重放
                </button>
              </>
            )}
            {row.repaired && (
              <button onClick={() => show(row.repaired!)}>
                <Check size={13} />
                验证记录
              </button>
            )}
            <button disabled={busy} onClick={() => read([row.id], append)}>
              加入自测
            </button>
          </div>
        </article>
      ))}
      <Pages page={page} total={count} onPage={setPage} />
    </div>
  )
}

export function Templates({ props, blocked, submit, show, report, append }: Props) {
  const [suites, setSuites] = useState<SuiteItem[]>([])
  const [detail, display] = useState<Suite>()
  const [name, setName] = useState('')
  const [working, setWorking] = useState(false)
  const [revision, setRevision] = useState(0)
  const [all, setAll] = useState(false)
  const [page, setPage] = useState(1)
  const [total, setTotal] = useState(0)
  const generation = useRef(0)
  const [fromSamples, setFromSamples] = useState(props.cases.length === 0)
  const cases = fromSamples ? props.samples : props.cases
  useEffect(() => {
    const current = ++generation.current
    display(undefined)
    setWorking(false)
    void api<{ templates: SuiteItem[]; count: number }>(
      '/runs/templates?page=' + page + (all ? '' : '&problem=' + encodeURIComponent(props.problemId)),
    )
      .then((data) => {
        if (current === generation.current) {
          setSuites(data.templates)
          setTotal(data.count)
          if (page > 1 && !data.templates.length) setPage(page - 1)
        }
      })
      .catch((e) => {
        if (current === generation.current) report(message(e))
      })
    return () => {
      generation.current++
    }
  }, [props.problemId, props.snapshotId, revision, all, page])
  async function save(previous?: SuiteItem) {
    if (previous && !window.confirm('用当前主解、依赖和所选用例更新这个单元？更新后需要重新验证。')) return
    setWorking(true)
    try {
      const snapshot = await props.save()
      await post('/runs/templates', { snapshot, name: previous?.name ?? name, cases, id: previous?.id })
      setName('')
      setPage(1)
      setRevision((n) => n + 1)
    } catch (e) {
      report(message(e))
    } finally {
      setWorking(false)
    }
  }
  async function remove(suite: SuiteItem) {
    if (!window.confirm('移除「' + suite.name + '」的模板验证单元？工作区原文件与历史运行记录会保留。'))
      return
    try {
      await post('/runs/templates/' + suite.id + '/delete', {})
      setRevision((n) => n + 1)
    } catch (e) {
      report(message(e))
    }
  }
  async function request(id: string, copy = false) {
    const current = generation.current
    setWorking(true)
    try {
      const row = await api<Suite>('/runs/templates/' + id)
      if (current !== generation.current) return
      if (copy) append(row.cases)
      else display(row)
    } catch (e) {
      if (current === generation.current) report(message(e))
    } finally {
      if (current === generation.current) setWorking(false)
    }
  }
  const canSave = cases.length > 0 && cases.every((c) => c.expected != null) && !working
  return (
    <div className="r-stack">
      <div className="r-row">
        <strong>个人模板测试 · {total}</strong>
        <label>
          <input
            type="checkbox"
            checked={all}
            onChange={(e) => {
              setAll(e.target.checked)
              setPage(1)
            }}
          />
          全部题目
        </label>
        <button disabled={!suites.length} onClick={() => window.print()}>
          <Printer size={14} />
          {total > 16 ? '打印本页清单' : '打印赛前清单'}
        </button>
      </div>
      <p className="r-muted">
        在工作区写好模板、依赖与例题入口，选择一组有预期输出的测试。修改依赖或切换运行环境后需重新验证。
      </p>
      <div className="r-actions">
        <input
          aria-label="验证单元名称"
          placeholder="如：并查集边界测试"
          maxLength={50}
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <select
          aria-label="模板用例"
          value={fromSamples ? 'samples' : 'custom'}
          onChange={(e) => setFromSamples(e.target.value === 'samples')}
        >
          <option value="custom">自测 {props.cases.length} 组</option>
          <option value="samples">样例 {props.samples.length} 组</option>
        </select>
        <button disabled={!canSave || !name.trim()} onClick={() => save()}>
          <ClipboardList size={14} />
          保存验证单元
        </button>
      </div>
      {createPortal(
        <div className="r-print">
          <h3>CodeBench · 赛前模板检查表 · 第 {page} 页</h3>
          <p>请核对本场规则是否允许使用资料。逐项检查语言标准、下标、复杂度、输入边界和依赖。</p>
          <table>
            <thead>
              <tr>
                <th>检查</th>
                <th>名称 / 来源</th>
                <th>依赖与用例数</th>
                <th>环境 / 状态</th>
              </tr>
            </thead>
            <tbody>
              {suites.map((row) => (
                <tr key={row.id}>
                  <td>□</td>
                  <td>
                    {row.name} · {row.problem}
                  </td>
                  <td>
                    {row.example.sources.join('、')} · {row.caseCount} 组
                  </td>
                  <td>
                    {row.example.language} {row.version} <Status verdict={row.status} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
        document.body,
      )}
      {suites.map((row) => (
        <article key={row.id} className="r-suite">
          <div className="r-row">
            <strong>
              {row.name} · {row.problem}
            </strong>
            <Status verdict={row.status} />
            <span className="r-muted">
              {row.caseCount} 组 · {row.example.language} {row.version}
            </span>
          </div>
          <div className="r-actions">
            {props.problemId === row.problem && (
              <>
                <button
                  disabled={blocked}
                  onClick={() =>
                    submit({ mode: 'template' }, undefined, '/runs/templates/' + row.id + '/verify')
                  }
                >
                  <Play size={13} />
                  用当前版本验证
                </button>
                <button disabled={!canSave} onClick={() => save(row)}>
                  更新单元
                </button>
              </>
            )}
            {row.latest && <button onClick={() => show(row.latest!)}>上次结果</button>}
            <button disabled={working} onClick={() => request(row.id, true)}>
              复制用例
            </button>
            <button
              disabled={working}
              onClick={() => (detail?.id === row.id ? display(undefined) : request(row.id))}
            >
              {detail?.id === row.id ? '收起文件' : '查看文件'}
            </button>
            <button onClick={() => remove(row)}>
              <Trash2 size={13} />
              移除
            </button>
          </div>
          {detail?.id === row.id && (
            <>
              {detail.example.sources.map((file) => (
                <details key={file}>
                  <summary>{file}</summary>
                  <Block title="保存时的内容" value={detail.example.files[file]} />
                  <button onClick={() => props.onAddFile(file, detail.example.files[file])}>
                    添加到当前工作区
                  </button>
                </details>
              ))}
              {detail.archive && (
                <details>
                  <summary>导入的验证摘要 · 请在本站重新验证</summary>
                  <p>
                    {detail.archive.created} · 版本 {detail.archive.version} · {detail.archive.verdict}
                  </p>
                  {detail.archive.cases.map((item, i) => (
                    <div key={i}>
                      {item.name} · {item.verdict}
                    </div>
                  ))}
                </details>
              )}
            </>
          )}
        </article>
      ))}
      <Pages page={page} total={total} onPage={setPage} />
    </div>
  )
}
