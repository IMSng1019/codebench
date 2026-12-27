import { Check, CircleAlert, CircleCheck, Copy, Info } from 'lucide-react'
import { useState } from 'react'
import { grade, labels } from './logic'
import type { CodeLocation, RunOptions, RunPanelProps } from './types'

export type Start = (options: RunOptions, frozenSnapshot?: number, endpoint?: string) => Promise<void>
export type ReportError = (error: string) => void
export type Jump = RunPanelProps['onJump']

export function Status({ verdict }: { verdict: string }) {
  const status = grade(verdict)
  const Icon = status === 'ok' ? CircleCheck : status === 'fail' ? CircleAlert : Info
  return (
    <span className={'r-state ' + status}>
      <Icon size={14} aria-hidden />
      {labels[verdict] ?? verdict}
    </span>
  )
}

export function CopyText({ value, label = '复制' }: { value: string; label?: string }) {
  const [state, setState] = useState('')
  return (
    <button
      className="r-link"
      type="button"
      title={label}
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(value)
          setState('已复制')
        } catch {
          setState('请手动复制')
        }
        window.setTimeout(() => setState(''), 1800)
      }}
    >
      {state === '已复制' ? <Check size={13} /> : <Copy size={13} />}
      {state || label}
    </button>
  )
}

export function Block({
  title,
  value,
  empty = '空',
  copy = true,
  mark,
}: {
  title: string
  value: string
  empty?: string
  copy?: boolean
  mark?: CodeLocation | { line: number; column: number }
}) {
  const large = value.length > 65536
  const body = value.slice(0, 65536).replace(/\r\n?/g, '\n')
  let content: React.ReactNode = body
  if (mark && mark.column > 0) {
    const lines = body.split('\n')
    const line = lines[mark.line - 1]
    if (line !== undefined) {
      const offset =
        lines.slice(0, mark.line - 1).join('\n').length +
        (mark.line === 1 ? 0 : 1) +
        Array.from(line)
          .slice(0, mark.column - 1)
          .join('').length
      const symbol = Array.from(body.slice(offset, offset + 2))[0] ?? ''
      content = (
        <>
          {body.slice(0, offset)}
          <mark>
            {symbol === ' ' ? '·' : symbol === '\t' ? '⇥' : symbol === '\n' ? '↵' : symbol || 'EOF'}
          </mark>
          {symbol === '\n' ? '\n' : ''}
          {body.slice(offset + symbol.length)}
        </>
      )
    }
  }
  return (
    <div className="r-block">
      <div className="r-row">
        <span>
          {title}
          {large ? ' · 仅预览前 65,536 字符' : ''}
        </span>
        {copy && <CopyText value={value} />}
      </div>
      <pre tabIndex={0}>{body || mark ? content : <span className="r-muted">{empty}</span>}</pre>
    </div>
  )
}

export function Diagnostics({ items, onJump }: { items?: CodeLocation[]; onJump: Jump }) {
  if (!items?.length) return null
  return (
    <div className="r-diagnostics">
      {items.map((item, i) => (
        <button className="r-link" key={i} onClick={() => onJump(item.file, item.line, item.column)}>
          <strong>
            {item.file}:{item.line}:{item.column}
          </strong>{' '}
          <span>{item.message}</span>
        </button>
      ))}
    </div>
  )
}
