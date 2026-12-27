import { useEffect, useRef, useState } from 'react'
import { ApiError, api, post } from '../api'
import { message } from './common'
import type { Conversation, Options, TeacherProps, Thread } from './types'

/** Serialise private drafts and metadata edits against the server's revision. */
export function useConversations(host: TeacherProps) {
  const { scope, subject, snapshotId, title } = host
  const [options, setOptions] = useState<Options>()
  const [chat, setChat] = useState<Conversation | null>(null)
  const [draft, setDraft] = useState('')
  const [status, setStatus] = useState('')
  const [conflict, setConflict] = useState(false)
  const unresolved = useRef(false)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [list, setList] = useState<Thread[]>([])
  const [model, setModel] = useState(0)
  const current = useRef<Conversation | null>(null)
  const queue = useRef(Promise.resolve())
  const timer = useRef<number | undefined>(undefined)
  const input = useRef('')
  const alive = useRef(true)
  const optionSeq = useRef(0)
  const initialized = useRef(false)
  const searchSeq = useRef(0)
  const snapshot = useRef(snapshotId)
  snapshot.current = snapshotId

  function lock() {
    unresolved.current = false
    setConflict(false)
    current.current = null
    input.current = ''
    setChat(null)
    setDraft('')
    setOptions(undefined)
    setList([])
    setLoading(false)
  }
  function fail(reason: unknown) {
    if (!alive.current) return
    if (reason instanceof ApiError && [401, 403].includes(reason.status)) lock()
    if (reason instanceof ApiError && reason.code === 'conflict') {
      unresolved.current = true
      setConflict(true)
      setStatus('草稿冲突')
    }
    setError(message(reason))
  }
  function show(row: Conversation, loadInput = false) {
    current.current = row
    if (!alive.current) return
    setChat(row)
    if (loadInput) {
      input.current = row.draft
      setDraft(row.draft)
      setStatus('')
    }
  }
  function serialized<T>(fn: () => Promise<T>) {
    const result = queue.current.then(fn)
    queue.current = result.then(
      () => {},
      () => {},
    )
    return result
  }
  async function read(id: number, replace = false) {
    const next = await api<Conversation>('/tutor/threads/' + id)
    if (!alive.current) return
    if (next.scope !== scope || next.subject !== subject) throw new Error('会话与当前主题不匹配。')
    const previous = current.current
    if (
      !replace &&
      previous?.id === id &&
      previous.revision !== next.revision &&
      next.draft !== previous.draft
    ) {
      // Reloading the transcript must not silently rebase a stale draft onto a newer
      // revision. A later blur or unmount could otherwise overwrite the other device.
      if (unresolved.current || input.current !== previous.draft) {
        fail(new ApiError('另一设备已修改提问草稿。请保留一个版本或另存为新会话。', 409, 'conflict'))
        show({ ...next, revision: previous.revision, draft: previous.draft })
      } else show(next, true)
    } else if (replace || previous?.id === id) show(next, replace)
  }
  async function fresh() {
    if (!alive.current) throw new Error('当前会话已关闭。')
    const head = await post<Thread>('/tutor/threads', {
      scope,
      subject,
      title: (title || '新会话').slice(0, 90),
    })
    const row: Conversation = { ...head, draft: '', summary: '', suggestion: '', turns: [], more: false }
    show(row)
    if (alive.current) setList((previous) => [head, ...previous])
    return row
  }
  async function loadOptions() {
    const serial = ++optionSeq.current
    const next = await post<Options>('/tutor/options', { scope, subject, snapshotId: snapshot.current })
    if (!alive.current || serial !== optionSeq.current) return
    setOptions(next)
    setList(next.threads)
    const first = initialized.current ? 0 : next.models[0]?.id || 0
    setModel((selected) => (next.models.some((entry) => entry.id === selected) ? selected : first))
    if (!initialized.current) {
      if (next.threads.length) await read(next.threads[0].id, true)
      initialized.current = true
    }
  }
  function save(value: string, force = false) {
    window.clearTimeout(timer.current)
    return serialized(async () => {
      if (unresolved.current) throw new ApiError('请先处理提问草稿冲突。', 409, 'conflict')
      const row = current.current || (value.trim() || force ? await fresh() : null)
      if (!row || row.draft === value) {
        if (alive.current && value === input.current) setStatus(value ? '草稿已存' : '')
        return row
      }
      if (alive.current) setStatus('保存中…')
      try {
        const head = await post<Thread>('/tutor/threads/' + row.id + '/edit', {
          action: 'draft',
          revision: row.revision,
          value,
        })
        if (current.current?.id === row.id) show({ ...current.current, ...head, draft: value })
        if (alive.current && value === input.current) setStatus(value ? '草稿已存' : '')
        return current.current
      } catch (e) {
        if (e instanceof ApiError && e.code === 'conflict') unresolved.current = true
        if (alive.current) setStatus('草稿未同步')
        throw e
      }
    })
  }
  function type(value: string) {
    input.current = value
    setDraft(value)
    if (unresolved.current) return
    setStatus('待保存')
    window.clearTimeout(timer.current)
    timer.current = window.setTimeout(() => void save(input.current).catch(fail), current.current ? 450 : 0)
  }

  async function edit(action: 'rename' | 'summary' | 'forget' | 'delete', value = '') {
    if (action !== 'delete') await save(input.current)
    await serialized(async () => {
      const row = current.current
      if (!row) return
      const returned = await post<Thread>('/tutor/threads/' + row.id + '/edit', {
        action,
        revision: row.revision,
        value,
        confirmed: true,
      })
      if (action === 'delete') {
        window.clearTimeout(timer.current)
        current.current = null
        input.current = ''
        setChat(null)
        setDraft('')
        setStatus('')
      } else {
        show({ ...row, ...returned })
        await read(row.id, true)
      }
    })
    await loadOptions()
  }
  async function choose(id?: number) {
    await save(input.current)
    await serialized(async () => {
      if (id) await read(id, true)
      else {
        const row = await fresh()
        show(row, true)
      }
    })
    setError('')
  }
  async function search(query: string) {
    const serial = ++searchSeq.current
    const found = await post<{ threads: Thread[] }>('/tutor/search', { scope, subject, query })
    if (alive.current && serial === searchSeq.current) setList(found.threads)
  }
  async function older() {
    const row = current.current
    if (!row?.turns.length) return
    const result = await api<Conversation>('/tutor/threads/' + row.id + '?before=' + row.turns[0].id)
    if (current.current?.id === row.id && current.current.turns[0]?.id === row.turns[0].id) {
      show({ ...current.current, turns: [...result.turns, ...row.turns], more: result.more })
    }
  }
  async function refresh() {
    await serialized(async () => {
      const row = current.current
      if (row) await read(row.id)
    })
    await loadOptions()
  }
  async function clearIfUnchanged(value: string) {
    if (input.current === value) {
      await save('')
      if (input.current === value) {
        input.current = ''
        setDraft('')
        setStatus('')
      }
    }
  }
  async function resolveConflict(fork: boolean) {
    window.clearTimeout(timer.current)
    await serialized(async () => {
      if (fork) await fresh()
      else if (current.current) await read(current.current.id, true)
      unresolved.current = false
      setConflict(false)
      setError('')
    })
    if (fork) await save(input.current)
  }

  useEffect(() => {
    alive.current = true
    return () => {
      alive.current = false
      window.clearTimeout(timer.current)
      if (!unresolved.current && current.current && current.current.draft !== input.current)
        void save(input.current).catch(() => {})
    }
  }, [])
  useEffect(() => {
    let ignore = false
    void loadOptions()
      .catch((e) => {
        if (!ignore) fail(e)
      })
      .finally(() => {
        if (!ignore) setLoading(false)
      })
    return () => {
      ignore = true
    }
  }, [snapshotId])

  return {
    options,
    chat,
    draft,
    type,
    status,
    loading,
    list,
    model,
    setModel,
    error,
    setError,
    lock,
    fail,
    refresh,
    edit,
    choose,
    search,
    older,
    save,
    clearIfUnchanged,
    conflict,
    resolveConflict,
  }
}
