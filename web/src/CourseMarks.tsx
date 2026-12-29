import { useRef, useState } from 'react'
import { Check, Circle, CircleCheck, RotateCcw, X } from 'lucide-react'
import { ApiError, post } from './api'
import { lessonName, useSite } from './site'
import type { Dashboard, Progress } from './types'
import { fail, flash } from './ui'

type Change = { ref: string; version: number }
type Receipt = { items: Change[]; done: boolean; label: string }

export function useCourseMarks(data?: Dashboard, refresh?: () => void) {
  const { catalog, dashboard, reload } = useSite()
  const source = data ?? dashboard
  const [pending, setPending] = useState(false)
  const [receipt, update] = useState<Receipt>()
  const lock = useRef(false)
  const sync = refresh ?? reload
  async function write(items: Change[], done: boolean, undo = false) {
    if (!items.length || lock.current) return false
    const origin = location.hash
    lock.current = true
    setPending(true)
    try {
      const { versions } = await post<{ versions: Record<string, number> }>(
        '/lesson/mark',
        undo ? { items, undo: true } : { items, done },
      )
      sync()
      if (origin !== location.hash) return false
      const label =
        items.length === 1 ? '「' + lessonName(catalog, items[0].ref) + '」' : items.length + ' 节课'
      if (undo) {
        update(undefined)
        flash('已撤销，' + label + '恢复了原来的进度')
      } else {
        update({ items: items.map(({ ref }) => ({ ref, version: versions[ref] })), done, label })
      }
      return true
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) {
        sync()
        update(undefined)
      }
      fail(error)
      return false
    } finally {
      setPending(false)
      lock.current = false
    }
  }
  function mark(refs: string[], done: boolean) {
    if (!source) return Promise.resolve(false)
    return write(
      refs.map((ref) => ({ ref, version: source.skills[ref].markVersion })),
      done,
    )
  }
  const notice = receipt && (
    <div className="mark-receipt row" role="status">
      <CircleCheck />
      <span className="grow">
        {receipt.label}
        {receipt.done ? '已标为完成' : '已移回未完成'}
      </span>
      <button className="link" disabled={pending} onClick={() => write(receipt.items, receipt.done, true)}>
        <RotateCcw />
        撤销
      </button>
      <button className="ghost icon" aria-label="收起进度提示" onClick={() => update(undefined)}>
        <X />
      </button>
    </div>
  )
  return { mark, pending, notice }
}

export function MarkButton({
  id,
  progress,
  actions,
  title,
}: {
  id: string
  progress: Progress
  actions: ReturnType<typeof useCourseMarks>
  title?: string
}) {
  const done = progress.lessonDone
  const action = done ? '取消完成' : '标为已完成'
  return (
    <button
      className="mark-button"
      title={done ? '取消完成，保留小测和练习记录' : '这节课我已经会了，只记录课程进度'}
      aria-label={title ? title + '，' + action : action}
      aria-pressed={done}
      disabled={actions.pending}
      onClick={() => actions.mark([id], !done)}
    >
      {done ? <CircleCheck /> : <Circle />}
      <span>{done ? '已完成' : action}</span>
      {done && !title && <span className="mark-undo">撤销</span>}
    </button>
  )
}

export function progressLabel(s: Progress) {
  if (s.mastered) return '已独立掌握'
  if (s.manual && s.status === '已掌握') return '自评已会'
  if (s.marked) return '已手动完成'
  if (s.checked) return '小测已通过'
  if (s.due) return '该复习了'
  return s.status === '未学' ? '' : s.status
}

export function CourseSummary({ progress }: { progress: Progress }) {
  return progress.lessonDone ? (
    <span className="course-summary row tight">
      <Check />
      课程已完成
      {progress.marked
        ? ' · 手动标记'
        : progress.checked
          ? ' · 小测通过'
          : progress.manual
            ? ' · 自评'
            : ' · 已掌握'}
    </span>
  ) : null
}
