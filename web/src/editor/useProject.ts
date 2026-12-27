import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ApiError, post } from '../api'
import { fail, flash, msg } from '../ui'
import type { LangID } from '../runs/types'
import type { Project, ProjectState, Snapshot, View } from '../types'

export type Sync = 'synced' | 'changed' | 'saving' | 'offline' | 'conflict' | 'rejected'
type Changes = Partial<Project>
export type Remake = {
  workspace?: number
  ref?: string
  lab?: string
  language?: LangID
  example?: boolean
  fresh?: boolean
}

function makeView(s: Snapshot) {
  const view = s.view || {}
  const active =
    view.active && view.active in s.files
      ? view.active
      : s.targets.find((t) => t.role === 'main')?.entry || Object.keys(s.files)[0]
  return {
    active,
    tabs: Array.from(new Set([...(view.tabs || []).filter((k) => Object.hasOwn(s.files, k)), active])),
    positions: view.positions || {},
  }
}
export async function fetchProject(id: string, extra?: string) {
  const req: Remake =
    id === 'lab'
      ? { lab: extra }
      : /^w\d+$/.test(id)
        ? { workspace: Number(id.slice(1)) }
        : { ref: id, example: extra === 'example' }
  return post<ProjectState>('/workspaces/open', req)
}

export function useProject(first: ProjectState) {
  const [data, setData] = useState(first)
  const live = useRef(first.snapshot)
  const [sync, setSync] = useState<Sync>('synced'),
    [message, setMessage] = useState('')
  const [dirty, mark] = useState<Set<string>>(new Set())
  const view = useRef<View>(makeView(first.snapshot))
  const [tabs, setTabs] = useState(view.current.tabs!)
  const [path, setPath] = useState(view.current.active!)
  const baseline = useRef(first.snapshot)
  const pending = useRef<Promise<number> | null>(null)
  const counter = useRef(0)
  const mounted = useRef(true)
  const timer = useRef(0)
  const imported = useRef(false)
  const expired = useRef(false)
  const opening = useRef(0)
  const viewTimer = useRef(0)
  const saveView = useCallback(async () => {
    const state = live.current
    if (expired.current || counter.current || pending.current) return
    await post('/workspaces/view', {
      workspace: state.workspace,
      version: state.version,
      view: view.current,
    })
  }, [])
  const positionChanged = useCallback(() => {
    window.clearTimeout(viewTimer.current)
    viewTimer.current = window.setTimeout(() => {
      if (mounted.current && navigator.onLine) saveView().catch(() => {})
    }, 1300)
  }, [saveView])
  const [remote, setRemote] = useState<Snapshot>()
  const publish = (s: Snapshot) => {
    live.current = s
    if (mounted.current) setData((d) => ({ ...d, snapshot: s }))
  }
  const open = useCallback((file: string, reset?: string[]) => {
    if (!Object.hasOwn(live.current.files, file)) return
    view.current.active = file
    const list = (reset || view.current.tabs || []).filter((t) => Object.hasOwn(live.current.files, t))
    view.current.tabs = Array.from(new Set([...list, file]))
    setTabs(view.current.tabs)
    setPath(file)
  }, [])
  const close = (file: string) => {
    if (tabs.length <= 1) return
    const result = tabs.filter((t) => t !== file)
    open(path === file ? result[result.length - 1] : path, result)
  }
  const replace = useCallback((state: ProjectState) => {
    counter.current = 0
    expired.current = false
    imported.current = false
    view.current = makeView(state.snapshot)
    setTabs(view.current.tabs!)
    setPath(view.current.active!)
    baseline.current = state.snapshot
    live.current = state.snapshot
    setData(state)
    setSync('synced')
    setMessage('')
    mark(new Set())
    setRemote(undefined)
  }, [])
  const inspectConflict = async () => {
    const info = await api<{ versions: { id: number }[] }>(
      '/workspaces/' + live.current.workspace + '/versions',
    )
    const source = await api<Snapshot>('/snapshots/' + info.versions[0].id)
    if (mounted.current) setRemote(source)
  }
  const save = useCallback(async (recordView = false): Promise<number> => {
    if (expired.current) throw new Error('版本冲突，请比较后再继续。')
    if (pending.current) {
      await pending.current
      if (!counter.current && !recordView) return live.current.id
    }
    if (!counter.current) {
      if (recordView) await saveView()
      if (!counter.current) return live.current.id
    }
    window.clearTimeout(timer.current)
    const job = async () => {
      if (mounted.current) setSync('saving')
      try {
        do {
          const frozen = live.current,
            serial = counter.current
          const fields = {
            workspace: frozen.workspace,
            version: frozen.version,
            files: frozen.files,
            targets: frozen.targets,
            folders: frozen.folders,
            cases: frozen.cases,
            view: view.current,
            import: imported.current,
          }
          const saved = await post<Pick<Snapshot, 'id' | 'version' | 'created'>>('/workspaces/save', fields)
          if (frozen.workspace !== live.current.workspace) throw new Error('工作区已切换。')
          baseline.current = { ...frozen, ...saved }
          publish({ ...live.current, ...saved })
          if (counter.current === serial) {
            counter.current = 0
            imported.current = false
            if (mounted.current) {
              mark(new Set())
              setSync('synced')
              setMessage('')
            }
          }
        } while (counter.current && mounted.current)
        return live.current.id
      } catch (e) {
        // A cursor-only save raced a newer draft. Leave that version untouched
        // and allow a clean tab to close, switch accounts or leave the page.
        if (recordView && !counter.current && e instanceof ApiError && e.status === 409) {
          if (mounted.current) setSync('synced')
          return live.current.id
        }
        if (mounted.current) {
          if (e instanceof ApiError && e.status === 409) {
            expired.current = true
            setSync('conflict')
            inspectConflict().catch(fail)
          } else if (e instanceof ApiError && e.status >= 400 && e.status < 500) setSync('rejected')
          else setSync('offline')
          setMessage(msg(e))
        }
        throw e
      } finally {
        pending.current = null
      }
    }
    pending.current = job()
    return pending.current
  }, [])
  const update = useCallback(
    (fields: Changes, isImport = false) => {
      const project = { ...live.current, ...fields }
      if (isImport) imported.current = true
      counter.current++
      publish(project)
      if (fields.files) {
        mark(
          new Set(
            Object.keys(fields.files).filter(
              (name) => fields.files![name] !== baseline.current.files[name],
            ),
          ),
        )
      }
      if (expired.current) return
      setSync('changed')
      clearTimeout(timer.current)
      timer.current = window.setTimeout(() => save().catch(() => {}), 850)
    },
    [save],
  )
  useEffect(() => {
    mounted.current = true
    const retry = () => {
      if (counter.current && !expired.current) save().catch(() => {})
    }
    const visibility = () => {
      if (document.visibilityState === 'hidden') retry()
    }
    const unload = (e: BeforeUnloadEvent) => {
      if (counter.current) {
        e.preventDefault()
        e.returnValue = true
      }
    }
    window.addEventListener('beforeunload', unload)
    document.addEventListener('visibilitychange', visibility)
    window.addEventListener('online', retry)
    const guard = async (viewOnly = false) => {
      if (counter.current || pending.current || viewOnly) await save(viewOnly)
    }
    window.dispatchEvent(new CustomEvent('cb:guard', { detail: guard }))
    return () => {
      window.dispatchEvent(new CustomEvent('cb:guard', { detail: null }))
      window.removeEventListener('beforeunload', unload)
      window.removeEventListener('online', retry)
      document.removeEventListener('visibilitychange', visibility)
      clearTimeout(timer.current)
      clearTimeout(viewTimer.current)
      if (counter.current && !expired.current) void save().catch(fail)
      mounted.current = false
    }
  }, [save])
  async function activate(args: Remake, flush = true) {
    const generation = ++opening.current
    const origin = live.current.workspace
    if (flush) await save(true)
    if (generation !== opening.current || origin !== live.current.workspace || !mounted.current) return
    const state = await post<ProjectState>('/workspaces/open', args)
    if (generation !== opening.current || origin !== live.current.workspace || !mounted.current) return
    // An edit can arrive while waiting for the other language. Persist it
    // against its own head before putting a different model on screen.
    if (counter.current || pending.current) await save(true)
    if (generation !== opening.current || origin !== live.current.workspace || !mounted.current) return
    if (origin === state.snapshot.workspace && state.snapshot.version < live.current.version) {
      setData((prior) => ({ ...state, snapshot: prior.snapshot }))
      return
    }
    replace(state)
  }
  const changeFile = (file: string, body: string) => {
    if (body !== live.current.files[file]) update({ files: { ...live.current.files, [file]: body } })
  }
  const add = (name: string, body: string) => {
    if (!name || Object.hasOwn(live.current.files, name)) return flash('文件名已存在或无效。', 'error')
    update({ files: { ...live.current.files, [name]: body } })
    open(name)
  }
  const takeRemote = (local: boolean) => {
    if (!remote) return
    const prior = live.current
    const priorView = view.current
    if (local) {
      replace({ ...data, snapshot: { ...prior, id: remote.id, version: remote.version, view: priorView } })
      baseline.current = remote
      update({ files: prior.files, targets: prior.targets, cases: prior.cases, folders: prior.folders })
    } else replace({ ...data, snapshot: remote })
  }
  return {
    data,
    live,
    sync,
    message,
    view,
    replace,
    update,
    save,
    activate,
    tabs,
    path,
    open,
    close,
    changeFile,
    add,
    dirty,
    positionChanged,
    isCurrent: (id: number) =>
      mounted.current && !expired.current && !counter.current && !pending.current && live.current.id === id,
    remote,
    takeRemote,
    inspectConflict,
  }
}
export type ProjectController = ReturnType<typeof useProject>
