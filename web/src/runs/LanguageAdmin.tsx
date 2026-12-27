import { CheckCircle2, Download, Package, RefreshCw, ShieldCheck } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api, post } from '../api'
import { languages, message, sizeText } from './logic'
import type { LangID } from './types'
import './runs.css'

interface Runtime {
  supports?: string[]
  version: string
  size: number
  enabled: boolean
  source: string
  image: string
}
type Action = 'install' | 'uninstall' | 'enable' | 'disable' | 'rollback'
interface AdminState {
  catalog: Record<LangID, { label: string; source: string; tag: string; download: number }>
  active: Partial<Record<LangID, Runtime>>
  previous: Partial<Record<LangID, Runtime>>
  progress: Partial<{ language: LangID; action: Action; step: string; percent: number; error: string }>
  retiring: number
}
const actionNames: Record<Action, string> = {
  install: '安装',
  enable: '启用',
  disable: '禁用',
  rollback: '回滚',
  uninstall: '卸载',
}
const busy = (state: AdminState) =>
  !!state.progress.action && !state.progress.error && state.progress.percent !== 100
const names = Object.keys(languages) as LangID[]

export function LanguageAdmin({ onChange }: { onChange?: () => void }) {
  const [state, setState] = useState<AdminState>()
  const [error, setError] = useState('')
  const [selected, setSelected] = useState<LangID[]>([])
  const [waiting, setWaiting] = useState(false)
  const attached = useRef(true)
  const delay = () => new Promise<void>((resolve) => window.setTimeout(resolve, 850))

  async function monitor(initial?: AdminState) {
    let data = initial ?? (await api<AdminState>('/runs/admin'))
    if (attached.current) setState(data)
    while (attached.current && busy(data)) {
      await delay()
      if (!attached.current) return data
      data = await api<AdminState>('/runs/admin')
      if (attached.current) setState(data)
    }
    return data
  }
  async function reload() {
    setError('')
    try {
      await monitor()
    } catch (e) {
      if (attached.current) setError(message(e))
    }
  }
  useEffect(() => {
    attached.current = true
    void reload()
    return () => {
      attached.current = false
    }
  }, [])

  async function execute(action: Action, ids: LangID[]) {
    if (waiting || !ids.length) return
    if (
      ['uninstall', 'rollback', 'disable'].includes(action) &&
      !window.confirm(
        '确定' +
          actionNames[action] +
          ' ' +
          ids.map((k) => languages[k]).join('、') +
          '？已保存的版本会保留，正在执行的任务可安全结束。',
      )
    )
      return
    setWaiting(true)
    setError('')
    try {
      for (const language of ids) {
        if (!attached.current) break
        const result = await monitor(await post<AdminState>('/runs/admin', { language, action }))
        if (result.progress.error) break
        if (attached.current) {
          setSelected((prev) => prev.filter((k) => k !== language))
          onChange?.()
        }
      }
    } catch (e) {
      if (attached.current) setError(message(e))
    } finally {
      if (attached.current) setWaiting(false)
    }
  }
  const working = waiting || !!(state && busy(state))
  return (
    <section className="r-manager card stack" aria-label="语言与运行环境">
      <div className="r-row">
        <h2>
          <Package size={20} /> 语言与运行环境
        </h2>
        <button disabled={working} onClick={reload}>
          <RefreshCw size={14} />
          刷新
        </button>
      </div>
      <p className="r-muted">
        安装仅使用服务器固定清单。校验来源、摘要并通过隔离编译与运行自检后，成员才可使用。
      </p>
      {error && (
        <p role="alert" className="r-error">
          {error}
        </p>
      )}
      {state ? (
        <>
          {state.progress.action && state.progress.language && (
            <div className="r-service-status" aria-live="polite">
              <div className="r-row">
                <strong>
                  {languages[state.progress.language]} · {actionNames[state.progress.action]}
                </strong>
                <span>
                  {state.progress.step} {state.progress.percent}%
                </span>
              </div>
              <progress max="100" value={state.progress.percent ?? 0} />
              {state.progress.error && (
                <div className="r-row">
                  <span className="r-error">{state.progress.error}</span>
                  <button
                    disabled={working}
                    onClick={() => execute(state.progress.action!, [state.progress.language!])}
                  >
                    重试
                  </button>
                </div>
              )}
            </div>
          )}
          <div className="r-environments">
            {names.map((id) => {
              const active = state.active[id],
                previous = state.previous[id],
                source = state.catalog[id]
              const same = Object.values(state.active).some((entry) => entry?.source === source.source)
              return (
                <article key={id}>
                  <div className="r-row">
                    <label>
                      {!active && (
                        <input
                          type="checkbox"
                          disabled={working}
                          checked={selected.includes(id)}
                          onChange={(e) =>
                            setSelected(
                              e.target.checked ? [...selected, id] : selected.filter((k) => k !== id),
                            )
                          }
                        />
                      )}
                      <strong>{languages[id]}</strong> {active && <span>{active.version}</span>}
                    </label>
                    {active?.enabled ? (
                      <span className="r-state ok">
                        <CheckCircle2 size={14} />
                        已启用
                      </span>
                    ) : (
                      <span className="r-muted">{active ? '已禁用' : '尚未安装'}</span>
                    )}
                  </div>
                  <div className="r-row">
                    <span>
                      {active
                        ? '镜像 ' + sizeText(active.size)
                        : same
                          ? '已有共享镜像，无需重复下载'
                          : '预计下载 ' + sizeText(source.download)}
                    </span>
                    <span className="r-actions">
                      {active && (
                        <>
                          <button
                            disabled={working}
                            onClick={() => execute(active.enabled ? 'disable' : 'enable', [id])}
                          >
                            {active.enabled ? '禁用' : '启用'}
                          </button>
                          {previous && (
                            <button disabled={working} onClick={() => execute('rollback', [id])}>
                              回滚至 {previous.version}
                            </button>
                          )}
                          <button disabled={working} onClick={() => execute('uninstall', [id])}>
                            卸载
                          </button>
                        </>
                      )}
                      <button disabled={working} onClick={() => execute('install', [id])}>
                        {active ? <RefreshCw size={14} /> : <Download size={14} />}
                        {active ? '重新校验安装' : '安装'}
                      </button>
                    </span>
                  </div>
                  <details>
                    <summary>来源与固定摘要 · {source.tag}</summary>
                    <code>{source.source}</code>
                    {active && (
                      <p>
                        已验证镜像 <code>{active.image}</code>
                      </p>
                    )}
                    {active && <p>自检通过 · {(active.supports ?? ['release']).join('、')}</p>}
                  </details>
                </article>
              )
            })}
          </div>
          <div className="r-row">
            <span className="r-muted">
              <ShieldCheck size={14} /> 卸载会立即停用，已退役的隔离镜像延后清理，基础层缓存可复用。
            </span>
            {selected.length > 0 && (
              <button disabled={working} className="primary" onClick={() => execute('install', selected)}>
                <Download size={15} />
                安装所选 {selected.length} 项
              </button>
            )}
          </div>
        </>
      ) : (
        !error && <p role="status">正在查询隔离节点…</p>
      )}
    </section>
  )
}
