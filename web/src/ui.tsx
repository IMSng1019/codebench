import { lazy, Suspense, useEffect, useRef, useState, type ReactNode } from 'react'
import { AlertCircle, ArrowUpRight, Check, Copy, LoaderCircle, Search, X } from 'lucide-react'
const RichText = lazy(() => import('./RichText'))
import { api } from './api'

export function go(page: string, id?: string | number, extra?: string) {
  const url =
    '#/' +
    page +
    (id == null ? '' : '/' + encodeURIComponent(id)) +
    (extra ? '/' + encodeURIComponent(extra) : '')
  if (location.hash !== url) location.hash = url
  else window.dispatchEvent(new CustomEvent('cb:refresh'))
}

export const work = (id: string) => go('work', id)
export const study = (id: string) => go('lesson', id)
export const msg = (e: unknown) => (e instanceof Error ? e.message : '操作失败，请重试。')
export function flash(text: string, type: 'error' | 'ok' | 'info' = 'ok') {
  window.dispatchEvent(new CustomEvent('cb:flash', { detail: { text, type } }))
}
export function fail(error: unknown) {
  flash(msg(error), 'error')
}
export function dateTime(when?: string | null) {
  if (!when) return '—'
  return new Date(when).toLocaleString('zh-CN', {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  })
}
export function period(seconds: number) {
  const n = Math.max(0, Math.floor(seconds))
  return [Math.floor(n / 3600), Math.floor(n / 60) % 60, n % 60]
    .map((v) => String(v).padStart(2, '0'))
    .join(':')
}
export function useData<T>(path: string | null, revision: unknown = 0) {
  const [state, setState] = useState<{ path: string; data?: T; error?: string }>()
  const [counter, bump] = useState(0)
  useEffect(() => {
    if (!path) {
      setState(undefined)
      return
    }
    const controller = new AbortController()
    api<T>(path, { signal: controller.signal })
      .then((data) => {
        if (!controller.signal.aborted) setState({ path, data })
      })
      .catch((e) => {
        if (!controller.signal.aborted) setState({ path, error: msg(e) })
      })
    return () => controller.abort()
  }, [path, revision, counter])
  return {
    data: state?.path === path ? state.data : undefined,
    error: state?.path === path ? state.error : undefined,
    refresh: () => bump((n) => n + 1),
  }
}
export function Load({ error, retry }: { error?: string; retry?: () => void }) {
  return (
    <div className="load" role="status">
      {error ? (
        <>
          <AlertCircle />
          {error}
          {retry && <button onClick={retry}>重试</button>}
        </>
      ) : (
        <>
          <LoaderCircle className="spin" />
          正在读取…
        </>
      )}
    </div>
  )
}
export function Empty({ children }: { children: ReactNode }) {
  return <div className="empty">{children}</div>
}
export function Brand() {
  return (
    <span className="brand">
      <img width="32" height="32" src="/mark.svg" alt="" />
      CodeBench
    </span>
  )
}
export function Modal({
  title,
  onClose,
  children,
  wide = false,
}: {
  title: string
  onClose: () => void
  children: ReactNode
  wide?: boolean
}) {
  const ref = useRef<HTMLDialogElement>(null)
  useEffect(() => {
    const dlg = ref.current!
    dlg.showModal()
    return () => dlg.close()
  }, [])
  return (
    <dialog
      ref={ref}
      className={'modal' + (wide ? ' wide' : '')}
      onCancel={(e) => {
        e.preventDefault()
        onClose()
      }}
      onMouseDown={(e) => {
        if (e.target === ref.current) {
          const r = ref.current.getBoundingClientRect()
          if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom)
            onClose()
        }
      }}
    >
      <div className="modal-head between">
        <h2>{title}</h2>
        <button className="icon ghost" aria-label="关闭" onClick={onClose}>
          <X />
        </button>
      </div>
      <div className="modal-body">{children}</div>
    </dialog>
  )
}
export function Query({
  value,
  onChange,
  placeholder = '搜索',
}: {
  value: string
  onChange: (s: string) => void
  placeholder?: string
}) {
  return (
    <label className="query">
      <Search size={17} />
      <input
        aria-label={placeholder}
        type="search"
        placeholder={placeholder}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </label>
  )
}
export function CopyButton({ text, label = '复制' }: { text: string; label?: string }) {
  const [ok, set] = useState(false)
  return (
    <button
      onClick={() =>
        navigator.clipboard
          .writeText(text)
          .then(() => {
            set(true)
            window.setTimeout(() => set(false), 1300)
          })
          .catch(fail)
      }
    >
      {ok ? <Check /> : <Copy />}
      {ok ? '已复制' : label}
    </button>
  )
}
export function saveBlob(blob: Blob, name: string) {
  const a = document.createElement('a')
  a.href = URL.createObjectURL(blob)
  a.download = name
  a.click()
  setTimeout(() => URL.revokeObjectURL(a.href), 2000)
}
export function download(text: string, name: string) {
  saveBlob(new Blob([text], { type: 'text/plain;charset=utf-8' }), name)
}
export function readBase64(file: File) {
  return new Promise<string>((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result).split(',')[1] || '')
    reader.onerror = () => reject(new Error('无法读取该文件。'))
    reader.readAsDataURL(file)
  })
}

const sources = new Set([
  'https://worldfinals.icpc.global/2026/about/',
  'https://icpc.global/worldfinals/programming-environment',
  'https://icpc.pku.edu.cn/docs/2026-08/77ea6405152140158e9730cac73e04ed.pdf',
  'https://docs.icpc.global/wp-content/uploads/2025/07/2025JudgingNotes.pdf',
  'https://clang.llvm.org/docs/AddressSanitizer.html',
  'https://clang.llvm.org/docs/UndefinedBehaviorSanitizer.html',
  'https://github.com/kth-competitive-programming/kactl/blob/main/content/contest/troubleshoot.txt',
])
export function safeLink(value: string): boolean {
  try {
    if (sources.has(value)) return true
    const url = new URL(value)
    if (
      url.protocol !== 'https:' ||
      url.host !== url.hostname ||
      url.username ||
      url.password ||
      url.search ||
      url.hash
    )
      return false
    if (url.hostname === 'codeforces.com')
      return /^\/problemset\/problem\/\d+\/[A-Z][A-Z\d]*$/.test(url.pathname)
    if (url.hostname === 'www.luogu.com.cn') return /^\/problem\/P\d+$/.test(url.pathname)
    if (url.hostname === 'www.oj7.cn') return /^\/(?:d\/[\w.%-]+\/)?p\/[\w.%-]+$/.test(url.pathname)
    return url.hostname === 'oi.wiki' && /^\/[a-z0-9-]+\/[a-z0-9/-]*$/.test(url.pathname)
  } catch {
    return false
  }
}
export function External({ url, children }: { url: string; children: ReactNode }) {
  if (!safeLink(url)) return null
  return (
    <a href={url} target="_blank" className="button" rel="noopener noreferrer" referrerPolicy="no-referrer">
      {children}
      <ArrowUpRight />
    </a>
  )
}
export function Markdown({ text, allowImages = true }: { text: string; allowImages?: boolean }) {
  return (
    <Suspense fallback={<div className="markdown">{text}</div>}>
      <RichText text={text} allowImages={allowImages} />
    </Suspense>
  )
}
export function Heading({ title, sub, children }: { title: string; sub?: string; children?: ReactNode }) {
  return (
    <div className="page-title between">
      <div>
        <h1>{title}</h1>
        {sub && <p className="muted">{sub}</p>}
      </div>
      {children && <div className="row wrap">{children}</div>}
    </div>
  )
}
export function Banner({ children }: { children: ReactNode }) {
  return (
    <div className="banner" role="status">
      <AlertCircle />
      {children}
    </div>
  )
}
export function Badge({ children, tone = '' }: { children: ReactNode; tone?: string }) {
  return <span className={'badge ' + tone}>{children}</span>
}
export function Toggle({
  label,
  value,
  onChange,
  disabled = false,
}: {
  label: string
  value: boolean
  onChange: (x: boolean) => void
  disabled?: boolean
}) {
  return (
    <label className="toggle">
      <input
        type="checkbox"
        checked={value}
        disabled={disabled}
        onChange={(e) => onChange(e.target.checked)}
      />
      {label}
    </label>
  )
}
