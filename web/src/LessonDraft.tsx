import { useCallback, useEffect, useRef, useState } from 'react'
import { CloudCheck, RefreshCw } from 'lucide-react'
import { api, ApiError, getActor, post } from './api'
import { useSite } from './site'
import { msg } from './ui'
import type { Lesson, LessonDraft, LessonSection } from './types'

const names: Record<LessonSection, string> = {
  start: '手算',
  demo: '演示',
  steps: '推导',
  trace: '推演表',
  proof: '证明',
  quiz: '小测',
}

function describe(draft: LessonDraft) {
  const demo = draft.demo
  const example =
    demo &&
    ('left' in demo
      ? '区间 [' + demo.left + ', ' + demo.right + ']，算到第 ' + demo.pos + ' 格'
      : (demo.last ? '最后一个 ≤ ' : '第一个 ≥ ') + demo.target + '，第 ' + demo.pos + ' 步')
  return [draft.prediction || '还没写下想法', example, draft.step ? '推演表第 ' + draft.step + ' 行' : '']
    .filter(Boolean)
    .join('\n')
}

export function useLessonDraft(item: Lesson) {
  const { lessonSaves, user } = useSite()
  const [draft, setDraft] = useState(item.progress)
  const [state, setState] = useState<'saved' | 'dirty' | 'saving' | 'failed' | 'conflict'>('saved')
  const [error, setError] = useState('')
  const [other, setOther] = useState<Lesson>()
  const values = useRef({
    revision: item.progressRevision,
    saved: item.progress,
    latest: item.progress,
    inflight: null as Promise<void> | null,
    conflict: false,
  })
  const timer = useRef<number | undefined>(undefined)
  const id = item.id
  const flush = useCallback(async () => {
    window.clearTimeout(timer.current)
    const data = values.current
    if (data.inflight) return data.inflight
    if (data.latest === data.saved || getActor() !== user.id) return
    if (data.conflict) throw new Error('请先选择要保留的手算，再离开这节课。')
    // One writer per open reader. Changes made while the request is running
    // are sent on the resulting revision, never in competition with it.
    async function save() {
      setState('saving')
      setError('')
      while (data.saved !== data.latest && getActor() === user.id) {
        const sending = data.latest
        const result = await api<{ revision: number }>('/lesson/step', {
          method: 'POST',
          keepalive: true,
          body: JSON.stringify({ step: 0, prediction: '', ...sending, ref: id, revision: data.revision }),
        })
        data.saved = sending
        data.revision = result.revision
      }
      setState('saved')
    }
    data.inflight = save()
      .catch(async (err) => {
        if (err instanceof ApiError && err.code === 'stale') {
          try {
            const remote = await post<Lesson>('/lesson', { ref: id, remember: false })
            data.conflict = true
            setOther(remote)
            setState('conflict')
          } catch (refreshError) {
            setError(msg(refreshError))
            setState('failed')
            throw refreshError
          }
        } else {
          setError(msg(err))
          setState('failed')
        }
        throw err
      })
      .finally(() => {
        data.inflight = null
      })
    return data.inflight
  }, [id, user.id])

  const trySave = useCallback(() => {
    void flush().catch(() => {})
  }, [flush])
  function change(patch: LessonDraft) {
    const data = values.current
    data.latest = { ...data.latest, ...patch }
    setDraft(data.latest)
    if (data.conflict) return
    setState('dirty')
    window.clearTimeout(timer.current)
    timer.current = window.setTimeout(trySave, 450)
  }

  useEffect(() => {
    const leave = (event: BeforeUnloadEvent) => {
      if (values.current.latest !== values.current.saved) {
        event.preventDefault()
        event.returnValue = true
        trySave()
      }
    }
    lessonSaves.add(flush)
    window.addEventListener('online', trySave)
    window.addEventListener('beforeunload', leave)
    window.addEventListener('pagehide', trySave)
    return () => {
      window.clearTimeout(timer.current)
      lessonSaves.delete(flush)
      window.removeEventListener('online', trySave)
      window.removeEventListener('beforeunload', leave)
      window.removeEventListener('pagehide', trySave)
    }
  }, [lessonSaves, flush, trySave])

  function resolve(useLocal: boolean) {
    if (!other) return
    const data = values.current
    data.conflict = false
    data.revision = other.progressRevision
    data.saved = other.progress
    setOther(undefined)
    setError('')
    if (useLocal) trySave()
    else {
      data.latest = data.saved
      setDraft(data.saved)
      setState('saved')
    }
  }

  const status = (
    <div className="draft-sync row tight" role="status">
      {state === 'conflict' ? (
        '两份手算不同'
      ) : state === 'failed' ? (
        <button className="link" onClick={trySave}>
          <RefreshCw />
          尚未同步，重试
        </button>
      ) : state === 'saved' ? (
        values.current.revision ? (
          <>
            <CloudCheck />
            手算已保存
          </>
        ) : (
          '手算会自动保存'
        )
      ) : (
        '正在保存…'
      )}
    </div>
  )
  const warning = other ? (
    <div className="draft-conflict stack" role="alert">
      <strong>另一页也改过这份手算。想保留哪一份？</strong>
      <div className="form-grid">
        <div>
          <small>本页</small>
          <pre>{describe(draft)}</pre>
        </div>
        <div>
          <small>已同步</small>
          <pre>{describe(other.progress)}</pre>
        </div>
      </div>
      <div className="row wrap">
        <button onClick={() => resolve(true)}>保留本页手算</button>
        <button onClick={() => resolve(false)}>采用已同步的手算</button>
      </div>
    </div>
  ) : state === 'failed' ? (
    <p className="danger small" role="alert">
      {error} 请保留本页，联网后会自动重试。
    </p>
  ) : null
  return { draft, change, status, warning }
}

export function LessonShortcuts({ item, jump }: { item: Lesson; jump: (section: LessonSection) => void }) {
  const recent = item.progress.section
  const links: LessonSection[] =
    item.id === 'prefix' || item.id === 'binary'
      ? ['demo', 'steps', 'trace', 'proof', 'quiz']
      : ['steps', 'trace', 'proof', 'quiz']
  return (
    <div className="lesson-shortcuts row wrap" role="group" aria-label="本课目录">
      {recent && recent !== 'start' && (
        <button className="link" onClick={() => jump(recent)}>
          继续上次的{names[recent]}
        </button>
      )}
      {links.map((k) => (
        <button key={k} className="text" aria-label={'跳到' + names[k]} onClick={() => jump(k)}>
          {names[k]}
        </button>
      ))}
    </div>
  )
}
