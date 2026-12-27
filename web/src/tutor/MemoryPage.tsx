import { Download, Pencil, Pin, Plus, Search, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, post } from '../api'
import { dateTime, Issue, message, toggle } from './common'
import { memoryKinds, type Memory, type MemoryKind, type MemoryList } from './types'

function localDate(iso?: string | null) {
  if (!iso) return ''
  const d = new Date(iso)
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset())
  return d.toISOString().slice(0, 16)
}

type Mutation = (change: Record<string, unknown>) => Promise<void>

function Editor({
  data,
  row,
  change,
  close,
  busy,
}: {
  data: MemoryList
  row: Memory | null
  change: Mutation
  close: () => void
  busy: boolean
}) {
  const [kind, setKind] = useState<MemoryKind>(row?.kind || 'preference')
  const [text, setText] = useState(row?.text || '')
  const [skill, setSkill] = useState(row?.skill || '')
  const [evidence, setEvidence] = useState(row?.evidence || [])
  const [expires, setExpires] = useState(localDate(row?.expires))
  const [pinned, setPinned] = useState(row?.pinned || false)
  const ready = text.trim() && (kind !== 'mistake' || (skill && evidence.length >= 2))
  const relevant = data.mistakes.filter((m) => m.skills.includes(skill))
  return (
    <form
      className="ai-form card"
      onSubmit={(event) => {
        event.preventDefault()
        if (!ready || busy) return
        void change({
          action: row ? 'edit' : 'create',
          id: row?.id,
          updated: row?.updated,
          confirmed: true,
          kind,
          text,
          skill,
          pinned,
          state: row?.state || 'active',
          evidence: kind === 'mistake' ? evidence : [],
          expires: expires ? new Date(expires).toISOString() : null,
        })
      }}
    >
      <div className="ai-between">
        <h3>{row ? '更正记忆' : '记住一条'}</h3>
        <button type="button" onClick={close}>
          取消
        </button>
      </div>
      <div className="ai-fields">
        <label>
          类型
          <select value={kind} onChange={(e) => setKind(e.target.value as MemoryKind)}>
            {Object.entries(memoryKinds).map(([id, name]) => (
              <option key={id} value={id}>
                {name}
              </option>
            ))}
          </select>
        </label>
        <label>
          适用范围
          <select
            value={skill}
            onChange={(e) => {
              setSkill(e.target.value)
              setEvidence([])
            }}
          >
            <option value="">{kind === 'mistake' ? '选择一项技能' : '跨专题'}</option>
            {data.lessons.map((row) => (
              <option key={row.id} value={row.id}>
                {row.title}
              </option>
            ))}
          </select>
        </label>
      </div>
      <label>
        内容
        <textarea
          required
          maxLength={180}
          rows={3}
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="例如，我习惯从 1 开始编号，讲代码时请保留我的变量名。"
        />
      </label>
      <small>只记自己的学习经验。请勿包含源码、私有题面、密码或他人资料。{text.length} / 180</small>
      {kind === 'mistake' && (
        <fieldset>
          <legend>选择至少两道有错因记录的练习</legend>
          {relevant.length < 2 && <p className="muted">证据还不足。一次失误可先记在个人笔记。</p>}
          {relevant.map((entry) => (
            <label className="ai-check" key={entry.id}>
              <input
                type="checkbox"
                checked={evidence.includes(entry.id)}
                onChange={() => setEvidence(toggle(evidence, entry.id))}
              />
              {entry.id} · {entry.cause}
            </label>
          ))}
        </fieldset>
      )}
      <div className="ai-fields">
        <label>
          到期时间（可选）
          <input type="datetime-local" value={expires} onChange={(e) => setExpires(e.target.value)} />
        </label>
        <label className="ai-check">
          <input type="checkbox" checked={pinned} onChange={(e) => setPinned(e.target.checked)} />
          优先列在备选材料中
        </label>
      </div>
      <div className="ai-line">
        <button type="submit" className="primary" disabled={busy || !ready}>
          确认保存
        </button>
      </div>
    </form>
  )
}

export function MemoryPage() {
  const [data, setData] = useState<MemoryList>()
  const [active, setActive] = useState<Memory | null | undefined>(undefined)
  const [error, setError] = useState('')
  const [query, setQuery] = useState('')
  const [busy, setBusy] = useState(false)
  const [filter, setFilter] = useState('all')
  const [refresh, setRefresh] = useState(0)
  useEffect(() => {
    let ignore = false
    api<MemoryList>('/tutor/memory')
      .then((d) => {
        if (!ignore) {
          setData(d)
          setError('')
        }
      })
      .catch((e) => {
        if (!ignore) setError(message(e))
      })
    return () => {
      ignore = true
    }
  }, [refresh])
  const change: Mutation = async (effect) => {
    if (busy) return
    setBusy(true)
    setError('')
    try {
      const updated = await post<MemoryList>('/tutor/memory', effect)
      setData(updated)
      setActive(undefined)
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }
  async function download() {
    try {
      const bundle = await post('/tutor/memory', { action: 'export' })
      const address = URL.createObjectURL(
        new Blob([JSON.stringify(bundle, null, 2)], { type: 'application/json' }),
      )
      const a = document.createElement('a')
      a.href = address
      a.download = 'CodeBench-长期记忆.json'
      a.click()
      window.setTimeout(() => URL.revokeObjectURL(address), 2000)
    } catch (e) {
      setError(message(e))
    }
  }
  const nameOf = (id: string) => data?.lessons.find((item) => item.id === id)?.title || id || '跨专题'
  const shown = data?.memories.filter(
    (row) =>
      (!query.trim() ||
        [row.text, row.source, nameOf(row.skill), memoryKinds[row.kind], ...row.evidence]
          .join(' ')
          .toLowerCase()
          .includes(query.trim().toLowerCase())) &&
      (filter === 'all' || row.kind === filter),
  )
  return (
    <section className="cb-ai ai-page" aria-label="长期记忆管理">
      <div className="ai-between">
        <div>
          <h2>长期记忆</h2>
          <p className="muted">你决定老师可以记住什么。每次讲题前，还能逐条选择要发送的记忆。</p>
        </div>
        {data && (
          <label className="ai-check">
            <input
              type="checkbox"
              role="switch"
              checked={data.enabled}
              disabled={busy}
              onChange={(e) => void change({ action: 'toggle', enabled: e.target.checked })}
            />
            {data.enabled ? '已启用' : '已关闭'}
          </label>
        )}
      </div>
      <Issue message={error} />
      {error && <button onClick={() => setRefresh((v) => v + 1)}>重新读取</button>}
      {!data && !error && <p className="muted">正在读取记忆…</p>}
      {data && (
        <>
          <div className="ai-line">
            <label className="ai-search">
              <Search size={16} />
              <input
                type="search"
                placeholder="搜索经验、来源、专题"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                aria-label="搜索记忆"
              />
            </label>
            <select value={filter} aria-label="筛选记忆类型" onChange={(e) => setFilter(e.target.value)}>
              <option value="all">全部类型</option>
              {Object.entries(memoryKinds).map(([key, name]) => (
                <option key={key} value={key}>
                  {name}
                </option>
              ))}
            </select>
            <button className="primary" disabled={!data.enabled || busy} onClick={() => setActive(null)}>
              <Plus size={16} />
              添加记忆
            </button>
          </div>
          {!data.enabled && (
            <p className="ai-note">
              长期记忆已关闭。已有条目仍可整理，不会用于讲题。之前引用过记忆的对话也不会再作为上下文发送。
            </p>
          )}
          {active !== undefined && data.enabled && (
            <Editor
              key={active?.id || 'new'}
              data={data}
              row={active}
              change={change}
              close={() => setActive(undefined)}
              busy={busy}
            />
          )}
          <div className="ai-cards">
            {shown?.map((row) => {
              const parameters = { id: row.id, updated: row.updated }
              return (
                <article className="ai-memory card" key={row.id}>
                  <div className="ai-between">
                    <small>
                      {row.pinned && <Pin size={13} />} {memoryKinds[row.kind]} · {nameOf(row.skill)}
                    </small>
                    <span className="ai-badge">
                      {row.expired
                        ? '已到期'
                        : row.unverified
                          ? '待核对'
                          : { active: '可选', paused: '已暂停', improved: '已改善' }[row.state]}
                    </span>
                  </div>
                  <p>{row.text}</p>
                  <small>
                    {row.source} · {dateTime(row.created)}
                  </small>
                  <small>
                    最近验证 {dateTime(row.verified)}
                    {row.expires && ' · 到期 ' + dateTime(row.expires)}
                  </small>
                  {row.evidence.length > 0 && <small>来源练习　{row.evidence.join('、')}</small>}
                  {row.unverified && (
                    <small>练习依据已更正或不再可用。本条暂停用于讲题，请重新核对。</small>
                  )}
                  {row.successes.length > 0 && <small>后续独立通过　{row.successes.join('、')}</small>}
                  <div className="ai-line">
                    <button disabled={busy || !data.enabled} onClick={() => setActive(row)}>
                      <Pencil size={14} />
                      更正
                    </button>
                    <button
                      disabled={busy}
                      onClick={() => void change({ ...parameters, action: 'pin', pinned: !row.pinned })}
                    >
                      {row.pinned ? '取消固定' : '固定'}
                    </button>
                    <button
                      disabled={busy || row.expired}
                      onClick={() =>
                        void change({
                          ...parameters,
                          action: 'state',
                          state: row.state === 'active' ? 'paused' : 'active',
                        })
                      }
                    >
                      {row.state === 'active' ? '暂停' : '恢复'}
                    </button>
                    <button
                      className="ai-danger"
                      disabled={busy}
                      onClick={() => {
                        if (window.confirm('删除这条记忆，并停止使用依赖它的对话上下文？'))
                          void change({ ...parameters, action: 'delete' })
                      }}
                    >
                      <Trash2 size={14} />
                      删除
                    </button>
                  </div>
                </article>
              )
            })}
          </div>
          {!shown?.length && (
            <p className="ai-empty">
              {data.memories.length
                ? '没有匹配的记忆。'
                : '还没有记忆。可以先写下一条讲解偏好，或在讲题后确认一条经验。'}
            </p>
          )}
          <div className="ai-between">
            <span className="muted">
              共 {data.memories.length} 条 ·
              删除记忆不会抹去独立练习记录。已发送的数据由服务商按其政策处理。
            </span>
            <div className="ai-line">
              <button onClick={() => void download()}>
                <Download size={15} />
                单独导出
              </button>
              <button
                className="ai-danger"
                disabled={busy || !data.memories.length}
                onClick={() => {
                  if (window.confirm('永久清空全部长期记忆，并停止使用相关上下文？此操作无法撤销。'))
                    void change({ action: 'clear', confirmed: true })
                }}
              >
                清空记忆
              </button>
            </div>
          </div>
        </>
      )}
    </section>
  )
}
