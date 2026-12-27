import {
  Bot,
  ChevronLeft,
  FileText,
  Gauge,
  History,
  Paperclip,
  Plus,
  Search,
  Square,
  Trash2,
} from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { post } from '../api'
import {
  attachmentCount,
  Confirmation,
  identifyMaterials,
  initialSelection,
  Materials,
  sameMaterial,
} from './Consent'
import { dateTime, Issue, QuotaView } from './common'
import { Reply, type Ask } from './Reply'
import { sendApproved, visibleText } from './stream'
import {
  hints,
  modes,
  type Material,
  type Mode,
  type Preview,
  type Question,
  type Selection,
  type TeacherProps,
} from './types'
import { useConversations } from './useConversations'

type Screen = 'chat' | 'history' | 'materials' | 'preview' | 'quota'
type Ready = { data: Preview; request: Question; draft: string }
type Conversations = ReturnType<typeof useConversations>

function HistoryList({
  session,
  back,
  select,
  edit,
}: {
  session: Conversations
  back: () => void
  select: (id?: number) => void
  edit: (action: 'rename' | 'summary' | 'delete', value?: string) => void
}) {
  const { chat, list } = session
  const [query, setQuery] = useState('')
  const [summary, setSummary] = useState(chat?.summary || '')
  const [title, setTitle] = useState(chat?.title || '')
  return (
    <section className="ai-form">
      <div className="ai-between">
        <button onClick={back}>
          <ChevronLeft size={15} />
          返回
        </button>
        <strong>当前主题的会话</strong>
        <button onClick={() => select()}>
          <Plus size={15} />
          新建
        </button>
      </div>
      <form
        className="ai-line"
        onSubmit={(e) => {
          e.preventDefault()
          void session.search(query).catch(session.fail)
        }}
      >
        <input
          value={query}
          type="search"
          maxLength={80}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="搜索标题、问题或回答"
          aria-label="搜索会话"
        />
        <button>
          <Search size={15} />
          查找
        </button>
      </form>
      <div className="ai-thread-list">
        {list.map((row) => (
          <button key={row.id} onClick={() => select(row.id)} aria-pressed={row.id === chat?.id}>
            <span>{row.title}</span>
            <small>{dateTime(row.updated)}</small>
          </button>
        ))}
        {!list.length && <small>没有匹配的会话。</small>}
      </div>
      {chat && (
        <>
          <div className="ai-line">
            <input
              aria-label="当前会话标题"
              type="text"
              maxLength={100}
              value={title}
              onChange={(e) => setTitle(e.target.value)}
            />
            <button disabled={!title.trim() || title === chat.title} onClick={() => edit('rename', title)}>
              重命名
            </button>
          </div>
          <label>
            我的会话摘要
            <textarea
              maxLength={2000}
              rows={5}
              placeholder="记录当前问题、已试方法和未解决的分歧。"
              value={summary}
              onChange={(e) => setSummary(e.target.value)}
            />
          </label>
          <small>摘要仅在原材料仍获准时才能用于同一会话。请检查并更正后再保存。</small>
          <div className="ai-line">
            {chat.suggestion && <button onClick={() => setSummary(chat.suggestion)}>从最近追问整理</button>}
            <button
              className="primary"
              disabled={chat.summary === summary}
              onClick={() => edit('summary', summary)}
            >
              确认摘要
            </button>
            <button
              className="ai-danger"
              onClick={() => {
                if (window.confirm('删除当前会话及其派生记忆？学习事实和用量会保留。')) edit('delete')
              }}
            >
              <Trash2 size={14} />
              删除会话
            </button>
          </div>
        </>
      )}
    </section>
  )
}

function TeacherSession(host: TeacherProps) {
  const session = useConversations(host)
  const { options, chat, draft, status, loading, model, error } = session
  const [mode, setMode] = useState<Mode>(
    host.scope === 'problem' ? 'full' : host.scope === 'review' ? 'review' : 'rephrase',
  )
  const [hint, setHint] = useState(1)
  const [screen, setScreen] = useState<Screen>('chat')
  const [selection, setSelection] = useState<Selection>(initialSelection)
  const [quotation, setQuotation] = useState<Material>()
  const [ready, setReady] = useState<Ready>()
  const [busy, setBusy] = useState(false)
  const [sending, setSending] = useState(false)
  const [live, setLive] = useState('')
  const [request, setRequest] = useState<number>()
  const [paused, setPaused] = useState(false)
  const [pendingQuestion, setPendingQuestion] = useState('')
  const alive = useRef(true)
  const controller = useRef<AbortController | null>(null)
  const inflight = useRef<number | undefined>(undefined)
  const body = useRef<HTMLDivElement>(null)
  const composer = useRef<HTMLTextAreaElement>(null)
  const follow = useRef(true)
  const selected = options?.models.find((row) => row.id === model)
  const disabled = busy || sending || !selected?.ready || session.conflict || loading
  const attachments: Material[] = identifyMaterials([
    ...(host.selection?.trim()
      ? [{ kind: 'selection' as const, label: '当前选段', text: host.selection }]
      : []),
    ...(quotation ? [quotation] : []),
    ...(host.materials || []).filter((entry) => entry.text.trim()),
  ])
  const hasSelectedSource = Boolean(
    host.selection?.trim() || host.materials?.some((item) => item.kind === 'run'),
  )
  // A changed selection, statement or run needs fresh consent. Do not carry over
  // a checked box when its source has silently changed beneath the teacher panel.
  const signature = JSON.stringify([host.selection, host.materials])
  const sources = useRef({ signature, snapshot: host.snapshotId })
  sources.current = { signature, snapshot: host.snapshotId }
  useEffect(() => {
    setSelection((prev) => ({
      ...prev,
      materials: prev.materials.filter((row) => row.label === '追问引用'),
    }))
    setReady(undefined)
    setScreen((prev) => (prev === 'preview' ? 'materials' : prev))
  }, [signature])
  useEffect(() => {
    setSelection((prev) => ({ ...prev, files: [] }))
    setReady(undefined)
    setScreen((prev) => (prev === 'preview' ? 'materials' : prev))
  }, [host.snapshotId])
  useEffect(() => {
    if (!options) return
    setSelection((prev) => ({
      ...prev,
      memoryIds: prev.memoryIds.filter((pk) => options.memories.some((m) => m.id === pk)),
    }))
  }, [options])
  useEffect(() => {
    if (hasSelectedSource && !sending) setScreen('materials')
  }, [host.selection, host.materials?.find((item) => item.kind === 'run')?.runId])
  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
      controller.current?.abort()
      if (inflight.current) void post('/tutor/stop', { turn: inflight.current }).catch(() => {})
    }
  }, [])
  useEffect(() => {
    if (body.current && screen === 'chat' && follow.current && !paused) {
      body.current.scrollTop = body.current.scrollHeight
    }
  }, [chat?.id, sending, live, screen, paused])

  function back() {
    setReady(undefined)
    setScreen('chat')
  }
  async function perform(work: () => Promise<void>) {
    if (busy || sending) return
    setBusy(true)
    session.setError('')
    try {
      await work()
    } catch (e) {
      session.fail(e)
    } finally {
      if (alive.current) setBusy(false)
    }
  }
  function choose(id?: number) {
    void perform(async () => {
      await session.choose(id)
      setSelection(initialSelection())
      setQuotation(undefined)
      follow.current = true
      back()
    })
  }
  function edit(action: 'rename' | 'summary' | 'delete' | 'forget', value?: string) {
    void perform(async () => {
      await session.edit(action, value)
      if (action === 'delete' || action === 'forget') {
        setSelection(initialSelection())
        setQuotation(undefined)
      }
      back()
    })
  }
  function preview() {
    void perform(async () => {
      const row = await session.save(draft, true)
      if (!row) return
      const form: Question = {
        ...selection,
        materials: selection.materials
          .filter((item) => attachments.some((candidate) => sameMaterial(candidate, item)))
          .map(({ kind, label, text, runId, sourceTurn }) => ({
            kind,
            label: label.slice(0, 120),
            text,
            runId,
            sourceTurn,
          })),
        thread: row.id,
        mode,
        hint,
        model,
        question: draft,
        snapshotId: host.snapshotId,
      }
      const response = await post<Preview>('/tutor/preview', form)
      if (!alive.current) return
      if (sources.current.snapshot !== host.snapshotId || sources.current.signature !== signature) {
        setScreen('materials')
        throw new Error('生成预览时，代码或材料已变化。请重新勾选。')
      }
      setReady({ data: response, request: form, draft })
      setScreen('preview')
      if (body.current) body.current.scrollTop = 0
    })
  }

  async function submit() {
    if (disabled || !ready || controller.current) return
    const channel = new AbortController()
    controller.current = channel
    setSending(true)
    setPaused(false)
    setLive('')
    setPendingQuestion(ready.data.question)
    session.setError('')
    setRequest(undefined)
    follow.current = true
    back()
    let revoked = false
    try {
      const end = await sendApproved(ready.request, ready.data.ticket, channel.signal, (event) => {
        if (!alive.current || channel.signal.aborted) return
        if (event.type === 'start') {
          setRequest(event.turn)
          inflight.current = event.turn
        }
        if (event.type === 'delta') setLive((previous) => previous + event.text)
      })
      if (!alive.current) return
      if (end.status === 'revoked') {
        revoked = true
        session.lock()
        session.setError(end.error)
        return
      }
      if (end.status === 'done') {
        await session.clearIfUnchanged(ready.draft)
        setSelection((prev) => ({
          ...prev,
          suspendMemory: false,
          materials: prev.materials.filter((m) => !m.sourceTurn),
        }))
        setQuotation(undefined)
      } else if (end.error) session.setError(end.error)
    } catch (e) {
      if (!channel.signal.aborted) session.fail(e)
    } finally {
      if (alive.current) {
        if (!revoked) await session.refresh().catch(session.fail)
        setLive('')
        setSending(false)
        setRequest(undefined)
        setPendingQuestion('')
      }
      controller.current = null
      inflight.current = undefined
    }
  }
  async function stop() {
    try {
      if (request) await post('/tutor/stop', { turn: request })
      else controller.current?.abort()
    } catch (e) {
      controller.current?.abort()
      session.fail(e)
    }
  }
  const ask: Ask = (next, prompt, context, level = 1, sourceTurn) => {
    if (busy || sending) return
    if (draft.trim() && draft !== prompt && !window.confirm('用这次追问替换输入框中的草稿？')) return
    setMode(next)
    setHint(level)
    session.type(prompt)
    const quote: Material | undefined = context
      ? { kind: 'selection', label: '追问引用', text: context.slice(0, 32000), sourceTurn }
      : undefined
    const remaining = selection.materials.filter((m) => m.label !== '追问引用')
    setQuotation(quote)
    setSelection({ ...selection, materials: quote ? [...remaining, quote] : remaining })
    if (next === 'debug' && attachments.some((m) => m.kind === 'run')) setScreen('materials')
    else composer.current?.focus()
  }
  function showPreview() {
    if (disabled) return
    if (
      mode === 'full' &&
      Object.keys(options?.files || {}).length &&
      !selection.files.length &&
      !selection.materials.some((row) => row.kind === 'selection')
    ) {
      setScreen('materials')
    } else preview()
  }
  if (!options)
    return (
      <div className="cb-ai ai-empty">
        <Issue message={error} />
        {loading ? (
          '正在读取会话…'
        ) : (
          <button onClick={() => void session.refresh().catch(session.fail)}>重新读取</button>
        )}
      </div>
    )
  const limits = options.quota.limits
  const left = limits ? Math.max(limits.daily_requests - options.quota.used.daily_requests, 0) : 0
  const count = attachmentCount(selection)
  return (
    <section className="cb-ai ai-teacher" aria-label="AI 老师">
      <header className="ai-line">
        <button
          title="管理本题会话"
          disabled={busy || sending}
          onClick={() => {
            setScreen('history')
            void session.search('').catch(session.fail)
          }}
        >
          <History size={15} />
          会话
        </button>
        <button aria-label="新会话" title="新会话" disabled={busy || sending} onClick={() => choose()}>
          <Plus size={15} />
        </button>
        <select
          aria-label="教学模型"
          disabled={busy || sending || !options.models.length}
          value={model}
          onChange={(e) => {
            session.setModel(Number(e.target.value))
            back()
          }}
        >
          {!model && <option value={0}>{options.models.length ? '请选择模型' : '暂无可用模型'}</option>}
          {options.models.map((row) => (
            <option key={row.id} value={row.id}>
              {row.provider} · {row.name}
              {row.ready ? '' : '（未绑定）'}
            </option>
          ))}
        </select>
        <button title="查看个人额度" disabled={sending} onClick={() => setScreen('quota')}>
          <Gauge size={15} />
          {limits ? '余 ' + left + ' 次' : '额度'}
        </button>
      </header>
      <div
        ref={body}
        className="ai-scroll"
        onScroll={(e) => {
          if (screen === 'chat') {
            const box = e.currentTarget
            follow.current = box.scrollTop + box.clientHeight >= box.scrollHeight - 72
          }
        }}
      >
        <div className="ai-stack" hidden={screen !== 'chat'}>
          {!selected?.ready && (
            <div className="ai-note">
              {!limits
                ? '尚未获得 AI 权限，请联系管理员。'
                : !selected
                  ? '请选择管理员已启用的模型。'
                  : '这个模型还没有匹配的服务端密钥。'}
              <p>可以继续查看个人笔记、学习课程和编辑代码。</p>
              {options.lesson && host.onLesson && (
                <button onClick={() => host.onLesson?.(options.lesson!.id)}>
                  学习 {options.lesson.title}
                </button>
              )}
            </div>
          )}
          {!chat?.turns.length && !sending && selected?.ready && (
            <div className="ai-empty">
              <strong>
                <Bot size={24} /> 从哪里开始？
              </strong>
              <p>选一段题面、代码或失败用例。发送前可以逐项核对。</p>
              <div className="ai-line">
                <button onClick={() => ask('meaning', '请用自己的话复述输入、输出和关键限制。')}>
                  先读懂题
                </button>
                <button onClick={() => ask('hint', '先给一个观察问题。')}>要一点提示</button>
                <button onClick={() => ask('quiz', '请用一个手算小题检查我的理解。')}>考考我</button>
              </div>
            </div>
          )}
          {chat?.more && <button onClick={() => void perform(session.older)}>读取更早的回答</button>}
          {chat?.turns.map((turn) => (
            <Reply
              key={turn.id}
              host={host}
              thread={chat.id}
              turn={turn}
              allowMemory={options.memoryEnabled && !turn.labels.some((item) => item.kind === 'memoryOff')}
              lesson={options.lesson || undefined}
              refresh={session.refresh}
              ask={ask}
            />
          ))}
          {sending && (
            <section className="ai-pair">
              <div className="ai-prompt">
                <p>{pendingQuestion}</p>
              </div>
              <div className="ai-between">
                <strong>
                  <Bot size={16} /> 正在讲解…
                </strong>
                <button onClick={() => setPaused(!paused)}>{paused ? '跟随新内容' : '暂停跟随'}</button>
              </div>
              {live ? (
                <p className="ai-preline">{visibleText(live)}</p>
              ) : (
                <small>等待服务商响应。只讲题意和分级提示会先检查内容再展示。</small>
              )}
            </section>
          )}
        </div>
        {screen === 'history' && <HistoryList session={session} back={back} select={choose} edit={edit} />}
        {screen === 'quota' && (
          <section className="ai-form">
            <div className="ai-between">
              <strong>我的额度</strong>
              <button onClick={back}>返回</button>
            </div>
            <QuotaView quota={options.quota} />
          </section>
        )}
        {screen === 'materials' && (
          <Materials
            options={options}
            choice={selection}
            change={setSelection}
            mode={mode}
            available={attachments}
            dirty={!!host.dirty}
            summary={chat?.summary || ''}
            close={back}
            preview={preview}
            disabled={disabled || !!(host.dirty && selection.files.length)}
            forget={
              chat
                ? () => {
                    if (window.confirm('清除本会话的附件授权、上下文引用和摘要？对话文字仍可回看。'))
                      edit('forget')
                  }
                : undefined
            }
          />
        )}
        {screen === 'preview' && ready && (
          <Confirmation
            data={ready.data}
            submit={() => void submit()}
            back={() => setScreen('materials')}
            disabled={disabled || !!(host.dirty && ready.request.files.length)}
          />
        )}
      </div>
      {session.conflict ? (
        <div className="ai-alert-wrap">
          <Issue message="另一设备已更新草稿。" />
          <button
            disabled={busy || sending}
            onClick={() =>
              void perform(async () => {
                await session.resolveConflict(false)
                back()
              })
            }
          >
            读取站内草稿
          </button>
          <button
            disabled={busy || sending}
            onClick={() =>
              void perform(async () => {
                await session.resolveConflict(true)
                setSelection(initialSelection())
                setQuotation(undefined)
                back()
              })
            }
          >
            另存为新会话
          </button>
        </div>
      ) : (
        error && (
          <div className="ai-alert-wrap">
            <Issue message={error} />
            <button onClick={() => session.setError('')}>知道了</button>
          </div>
        )
      )}
      {screen === 'chat' && (
        <div className="ai-composer">
          <div className="ai-line">
            <select
              value={mode}
              aria-label="讲解方式"
              disabled={sending}
              onChange={(e) => {
                setMode(e.target.value as Mode)
                setHint(1)
              }}
            >
              {Object.entries(modes).map(([key, name]) => (
                <option key={key} value={key}>
                  {name}
                </option>
              ))}
            </select>
            {mode === 'hint' && (
              <select
                value={hint}
                aria-label="提示级别"
                disabled={sending}
                onChange={(e) => setHint(Number(e.target.value))}
              >
                {hints.map((label, i) => (
                  <option key={label} value={i + 1}>
                    {i + 1} · {label}
                  </option>
                ))}
              </select>
            )}
            <button disabled={busy || sending} onClick={() => setScreen('materials')}>
              <Paperclip size={14} />
              材料 {count || ''}
            </button>
            <small>{status}</small>
          </div>
          <textarea
            ref={composer}
            aria-label="向 AI 老师提问"
            rows={2}
            maxLength={6000}
            disabled={loading}
            value={draft}
            onChange={(e) => session.type(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) {
                e.preventDefault()
                showPreview()
              }
            }}
            placeholder="写下思路或疑问，Ctrl + Enter 预览"
          />
          <div className="ai-between">
            <small>
              {host.dirty
                ? '代码待保存'
                : options.version
                  ? 'v' +
                    options.version +
                    ' · ' +
                    (selection.files.length ? '已选 ' + selection.files.length + ' 个文件' : '未附源码')
                  : '仅发送核对过的材料'}
            </small>
            {sending ? (
              <button className="ai-danger" onClick={() => void stop()}>
                <Square size={14} />
                停止生成
              </button>
            ) : (
              <button className="primary" disabled={disabled} onClick={showPreview}>
                <FileText size={14} />
                {mode === 'full' ? modes.full : '预览提问'}
              </button>
            )}
          </div>
        </div>
      )}
    </section>
  )
}

export function Teacher(props: TeacherProps) {
  if (props.disabled) return <div className="cb-ai ai-empty">当前训练已关闭 AI 辅助。</div>
  return <TeacherSession key={props.scope + '|' + props.subject} {...props} />
}
