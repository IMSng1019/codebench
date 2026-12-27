import {
  ArrowRight,
  ChevronDown,
  CornerUpLeft,
  ExternalLink,
  FileCheck,
  NotebookPen,
  Repeat2,
} from 'lucide-react'
import { useState, type RefObject } from 'react'
import { post } from '../api'
import { CopyText, Issue, message, toggle } from './common'
import type { Advice, Review, TeacherProps, Turn } from './types'

export type ActionProps = {
  turn: Turn
  host: TeacherProps
  refresh: () => Promise<void>
  allowMemory: boolean
}
type PatchView = { files: Record<string, string>; version: number; ticket: string }

export function Changes({ turn, host, refresh }: ActionProps) {
  const [selected, setSelected] = useState<number[]>([])
  const [preview, setPreview] = useState<PatchView>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const stale = host.dirty || turn.snapshotId !== host.snapshotId
  if (!turn.changes.length && !turn.rejected && !turn.undo) return null
  const path = '/tutor/turns/' + turn.id
  async function handle(action: 'preview' | 'apply' | 'copy' | 'undo') {
    if (busy || host.dirty) return
    if (action !== 'preview') {
      const warning = {
        copy: '在独立副本中保存所选修改，并转到该副本测试？原稿保持不变。',
        apply: '确认将所选修改保存为新的代码快照？',
        undo: '确认用应用修改前的源文件创建新快照？',
      }[action]
      if (!window.confirm(warning)) return
    }
    setBusy(true)
    setError('')
    try {
      const change = { snapshotId: turn.snapshotId, selected }
      if (action === 'preview') {
        setPreview(await post<PatchView>(path, { action, ...change }))
      } else {
        const result = await post<{ snapshotId: number }>(path, {
          action,
          ...change,
          ticket: preview?.ticket,
          edit: turn.undo,
          confirmed: true,
        })
        setPreview(undefined)
        setSelected([])
        await refresh()
        host.onPatched?.(result.snapshotId)
      }
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="ai-patch">
      <div className="ai-between">
        <strong>逐处核对 · v{turn.version}</strong>
        {turn.undo && (
          <button disabled={busy || host.dirty} onClick={() => void handle('undo')}>
            <CornerUpLeft size={14} />
            撤销修改
          </button>
        )}
      </div>
      {turn.rejected > 0 && <small>另有 {turn.rejected} 处未能唯一匹配原文，仅保留文字建议。</small>}
      {turn.changes.map((edit, i) => (
        <div className="ai-change" key={i}>
          <label className="ai-check">
            <input
              disabled={busy || stale}
              type="checkbox"
              checked={selected.includes(i + 1)}
              onChange={() => {
                setSelected(toggle(selected, i + 1))
                setPreview(undefined)
              }}
            />
            {edit.file} · 第 {edit.line} 行
          </label>
          <pre>
            <del>− {edit.old}</del>
            {'\n'}
            <ins>+ {edit.new}</ins>
          </pre>
          {edit.why && <small>{edit.why}</small>}
        </div>
      ))}
      {stale ? (
        <small>原稿未同步或版本已变化。请用最新快照重新讲题，旧建议不会覆盖当前代码。</small>
      ) : (
        <button disabled={busy || !selected.length} onClick={() => void handle('preview')}>
          查看修正版全文
        </button>
      )}
      {preview && !stale && (
        <>
          {Object.entries(preview.files).map(([path, code]) => (
            <div key={path}>
              <div className="ai-between">
                <strong>{path}</strong>
                <CopyText text={code} />
              </div>
              <pre>{code}</pre>
            </div>
          ))}
          <small>尚未运行。请在工作台主动回放原失败用例、题面样例与关键边界。</small>
          <div className="ai-line">
            <button disabled={busy} onClick={() => void handle('copy')}>
              在副本上测试
            </button>
            <button className="primary" disabled={busy} onClick={() => void handle('apply')}>
              应用选中修改
            </button>
          </div>
        </>
      )}
      <Issue message={error} />
    </div>
  )
}

function originalUrl(option: Advice) {
  const candidate = option.url
  if (
    /^https:\/\/www\.luogu\.com\.cn\/problem\/P\d+$/.test(candidate) &&
    candidate.endsWith('/' + option.id)
  )
    return candidate
  if (
    /^https:\/\/codeforces\.com\/problemset\/problem\/\d+\/[A-Z]\d*$/.test(candidate) &&
    candidate.endsWith('/' + option.id)
  )
    return candidate
  return undefined
}

export function AdviceList({ turn, host, refresh }: ActionProps) {
  const [shown, setShown] = useState(() => turn.recommendations.slice(0, 3).map((entry) => entry.id))
  const [hide, setHide] = useState(true)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const entries = turn.recommendations
  const ids = shown.filter((id) => entries.some((entry) => entry.id === id))
  const active = [...ids, ...entries.map((row) => row.id).filter((id) => !ids.includes(id))].slice(0, 3)
  async function plan(problem: string) {
    setBusy(true)
    setError('')
    setNotice('')
    try {
      await post('/tutor/turns/' + turn.id, { action: 'plan', problem, confirmed: true })
      setNotice('已加入计划。')
      await refresh()
      window.dispatchEvent(new Event('cb:refresh'))
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <section className="ai-advice">
      {entries.length > 0 && (
        <div className="ai-between">
          <small>从已核验的候选中选择</small>
          <button onClick={() => setHide(!hide)}>{hide ? '查看理由与差别' : '隐藏训练线索'}</button>
        </div>
      )}
      {active.map((id, index) => {
        const row = entries.find((entry) => entry.id === id)!
        const other = entries.find(
          (r) =>
            !active.includes(r.id) &&
            (!r.external || active.some((k) => k !== id && !entries.find((e) => e.id === k)?.external)),
        )
        return (
          <article key={id} className="ai-suggestion">
            <strong>{row.title}</strong>
            <small title={row.difficultySource}>
              {row.source} · {row.difficulty} · 约 {row.minutes} 分钟
            </small>
            {!hide && (
              <>
                <p>{row.reason}</p>
                {row.difference !== row.reason && <small>{row.difference}</small>}
                {row.difficultySource && <small>{row.difficultySource}</small>}
              </>
            )}
            <div className="ai-line">
              {row.external ? (
                originalUrl(row) && (
                  <a href={originalUrl(row)} target="_blank" rel="noreferrer noopener">
                    打开原题 <ExternalLink size={13} />
                  </a>
                )
              ) : host.onProblem ? (
                <button onClick={() => host.onProblem?.(row.id)}>
                  马上练 <ArrowRight size={14} />
                </button>
              ) : (
                <a href={'#/work/' + encodeURIComponent(row.id)}>马上练</a>
              )}
              <button disabled={busy} onClick={() => void plan(id)}>
                加入计划
              </button>
              {other && (
                <button onClick={() => setShown(active.map((k, i) => (i === index ? other.id : k)))}>
                  <Repeat2 size={14} />
                  换一道
                </button>
              )}
            </div>
          </article>
        )
      })}
      {(!entries.some((r) => !r.external) || active.length < 2) && (
        <small>
          {turn.labels.some((row) => row.kind === 'candidates')
            ? '合适的站内候选不足。可回到地图选择其他专题或重练。'
            : '本轮未使用候选清单。'}
        </small>
      )}
      {notice && <small role="status">{notice}</small>}
      <Issue message={error} />
    </section>
  )
}

export function Examples({ turn, host }: ActionProps) {
  const [notice, setNotice] = useState('')
  if (!turn.cases.length && !turn.draftFiles.length) return null
  return (
    <div className="ai-form">
      {turn.cases.map((sample, index) => (
        <details key={index}>
          <summary>建议反例 {index + 1} · 尚未实测</summary>
          <p>输入</p>
          <pre>{sample.input}</pre>
          {sample.expected === null ? (
            <span className="muted">无预期输出</span>
          ) : (
            <>
              <p>手推预期</p>
              <pre>{sample.expected || '（空输出）'}</pre>
            </>
          )}
          <div className="ai-line">
            {host.onCase && (
              <button
                onClick={() => {
                  host.onCase?.(sample.input, sample.expected ?? undefined)
                  setNotice('反例已交给工作台，请检查输入是否合法。')
                }}
              >
                加入自测
              </button>
            )}
            <CopyText text={sample.input} label="复制输入" />
          </div>
        </details>
      ))}
      {turn.draftFiles.map((draft, index) => (
        <details key={index}>
          <summary>{draft.name} · 未验证的程序草稿</summary>
          <pre>{draft.content}</pre>
          <div className="ai-line">
            <CopyText text={draft.content} />
            {host.onDraftFile && (
              <button
                disabled={host.dirty}
                onClick={() => {
                  if (window.confirm('将 ' + draft.name + ' 作为新文件加入当前工作区？不会自动执行。')) {
                    host.onDraftFile?.(draft.name, draft.content)
                  }
                }}
              >
                确认加入工作区
              </button>
            )}
          </div>
        </details>
      ))}
      {notice && <small role="status">{notice}</small>}
    </div>
  )
}

export function ReviewCard({ turn, host, refresh, allowMemory }: ActionProps) {
  const [review, setReview] = useState<Review>(
    turn.review || { cause: '', evidence: '', next: '', problem: '' },
  )
  const [remember, setRemember] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [saved, setSaved] = useState(turn.reviewSaved)
  async function submit() {
    setBusy(true)
    setError('')
    try {
      await post('/tutor/turns/' + turn.id, {
        action: 'review',
        confirmed: true,
        ...review,
        memory:
          allowMemory && remember ? { kind: 'method', text: review.next, confirmed: true } : undefined,
      })
      setSaved(true)
      await refresh()
      host.onReview?.()
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }
  if (saved)
    return (
      <span className="ai-badge">
        <FileCheck size={14} />
        复盘已确认
      </span>
    )
  return (
    <details className="ai-review" open={turn.mode === 'review'}>
      <summary>
        编辑复盘建议 <ChevronDown size={14} />
      </summary>
      <form
        className="ai-form"
        onSubmit={(e) => {
          e.preventDefault()
          void submit()
        }}
      >
        <small>请先核对本题证据。只有确认后的内容会进入学习记录。</small>
        {(['cause', 'evidence', 'next'] as const).map((field) => (
          <label key={field}>
            {{ cause: '具体卡点', evidence: '判断依据', next: '下次怎么判断' }[field]}
            <textarea
              rows={2}
              required
              maxLength={500}
              value={review[field]}
              onChange={(e) => setReview({ ...review, [field]: e.target.value })}
            />
          </label>
        ))}
        <label>
          加入下一项练习
          <select
            value={review.problem}
            onChange={(e) => setReview({ ...review, problem: e.target.value })}
          >
            <option value="">本次不加题</option>
            {turn.recommendations.map((entry) => (
              <option key={entry.id} value={entry.id}>
                {entry.title}
              </option>
            ))}
          </select>
        </label>
        {allowMemory && (
          <label className="ai-check">
            <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} />
            将“下次怎么判断”记作已确认的长期纠正方法（限 180 字）
          </label>
        )}
        <Issue message={error} />
        <button disabled={busy} type="submit" className="primary">
          确认复盘与计划
        </button>
      </form>
    </details>
  )
}

export function Capture({
  turn,
  refresh,
  article,
  thread,
  allowMemory,
}: ActionProps & { article: RefObject<HTMLElement | null>; thread: number }) {
  const [kind, setKind] = useState<'note' | 'template' | 'memory'>('note')
  const [title, setTitle] = useState('讲题笔记')
  const [body, setBody] = useState('')
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [visible, setVisible] = useState(false)
  function open() {
    const selection = window.getSelection()
    if (
      selection &&
      article.current?.contains(selection.anchorNode) &&
      article.current.contains(selection.focusNode)
    ) {
      const selected = selection.toString().trim()
      if (selected) setBody(selected)
    }
    setVisible(!visible)
    setNotice('')
    setError('')
  }
  async function save() {
    setBusy(true)
    setError('')
    try {
      if (kind === 'memory') {
        if (!allowMemory) throw new Error('本轮已暂停记忆。')
        await post('/tutor/memory', {
          action: 'create',
          thread,
          turn: turn.id,
          kind: 'preference',
          text: body,
          confirmed: true,
        })
      } else {
        await post('/tutor/turns/' + turn.id, {
          action: 'save',
          category: kind,
          title,
          body,
          confirmed: true,
        })
      }
      setNotice(kind === 'memory' ? '已记为本人确认的偏好。' : '已保存。')
      setBody('')
      setVisible(false)
      await refresh()
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <div>
      <button onClick={open}>
        <NotebookPen size={14} />
        {visible ? '收起' : allowMemory ? '保存选段 / 记住' : '保存选段'}
      </button>
      {notice && <small role="status">{notice}</small>}
      {visible && (
        <form
          className="ai-form ai-note"
          onSubmit={(e) => {
            e.preventDefault()
            void save()
          }}
        >
          <label>
            保存为
            <select value={kind} onChange={(e) => setKind(e.target.value as typeof kind)}>
              <option value="note">个人笔记</option>
              <option value="template">个人模板</option>
              {allowMemory && <option value="memory">我确认的偏好</option>}
            </select>
          </label>
          {kind !== 'memory' && (
            <label>
              标题
              <input maxLength={140} required value={title} onChange={(e) => setTitle(e.target.value)} />
            </label>
          )}
          <label>
            内容
            <textarea
              rows={4}
              required
              value={body}
              placeholder="先选中讲解中的文字，或在这里写下自己的理解。"
              onChange={(e) => setBody(e.target.value)}
            />
          </label>
          {kind === 'memory' && (
            <small>
              只保留自己的短偏好，限 180 字，不包含题面、代码、令牌或他人资料。删除来源会话时将一并忘记。
            </small>
          )}
          <Issue message={error} />
          <button type="submit" disabled={busy || !body.trim() || (kind === 'memory' && body.length > 180)}>
            确认保存
          </button>
        </form>
      )}
    </div>
  )
}
