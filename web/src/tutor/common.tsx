import { Check, Copy, TriangleAlert } from 'lucide-react'
import { useState } from 'react'
import type { Quota } from './types'

export function message(error: unknown) {
  return error instanceof Error ? error.message : '操作未完成，请重试。'
}

export function dateTime(value: string) {
  return new Date(value).toLocaleString('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  })
}

export function toggle<T>(values: T[], value: T) {
  return values.includes(value) ? values.filter((row) => row !== value) : [...values, value]
}

export function Issue({ message: text }: { message: string }) {
  if (!text) return null
  return (
    <div className="ai-issue" role="alert">
      <TriangleAlert size={15} />
      {text}
    </div>
  )
}

export function CopyText({ text, label = '复制' }: { text: string; label?: string }) {
  const [state, setState] = useState('')
  async function copy() {
    try {
      await navigator.clipboard.writeText(text)
      setState('已复制')
    } catch {
      setState('请手动复制')
    }
    window.setTimeout(() => setState(''), 2000)
  }
  return (
    <button type="button" onClick={copy}>
      {state === '已复制' ? <Check size={14} /> : <Copy size={14} />}
      {state || label}
    </button>
  )
}

export function QuotaView({ quota }: { quota: Quota }) {
  const { limits, used } = quota
  if (!limits) return <p className="muted">管理员授权后才能使用模型。</p>
  return (
    <div className="ai-quota">
      {(['daily', 'monthly'] as const).map((period) => {
        const count = period === 'daily' ? 'daily_requests' : 'monthly_requests'
        const tokens = period === 'daily' ? 'daily_tokens' : 'monthly_tokens'
        const reset = period === 'daily' ? quota.dayReset : quota.monthReset
        return (
          <div key={period}>
            <strong>
              {period === 'daily' ? '今日' : '本月'}可用 {Math.max(limits[count] - used[count], 0)} /{' '}
              {limits[count]} 次
            </strong>
            <progress max={limits[count]} value={Math.min(limits[count], used[count])} />
            <span>
              {limits[tokens]
                ? '剩余 ' + Math.max(limits[tokens] - used[tokens], 0).toLocaleString()
                : '已计 ' + used[tokens].toLocaleString()}{' '}
              token
            </span>
            <small>{dateTime(reset)} 重置</small>
          </div>
        )
      })}
      <small>
        本月含 {used.estimated} 次保守估算。单次中断或未返回用量时按预留值结算。全站仍有共享上限。
      </small>
    </div>
  )
}
