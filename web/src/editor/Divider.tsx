import { useRef, type PointerEvent, type RefObject } from 'react'

export function Divider({
  axis,
  container,
  value,
  low,
  high,
  reset,
  onChange,
  onSave,
  reversed = false,
  label,
}: {
  axis: 'x' | 'y'
  container: RefObject<HTMLDivElement | null>
  value: number
  low: number
  high: number
  reset: number
  onChange: (n: number) => void
  onSave: (n: number) => void
  reversed?: boolean
  label: string
}) {
  const drag = useRef<number | null>(null)
  function measure(e: PointerEvent<HTMLDivElement>) {
    const rect = container.current!.getBoundingClientRect()
    const ratio = axis === 'x' ? (e.clientX - rect.left) / rect.width : (e.clientY - rect.top) / rect.height
    return Math.max(low, Math.min(high, Math.round(100 * (reversed ? 1 - ratio : ratio))))
  }
  function change(n: number) {
    const v = Math.max(low, Math.min(high, n))
    onChange(v)
    onSave(v)
  }
  return (
    <div
      role="separator"
      className={'divider divider-' + axis}
      tabIndex={0}
      title={label + '，双击复位'}
      aria-label={label}
      aria-orientation={axis === 'x' ? 'vertical' : 'horizontal'}
      aria-valuemin={low}
      aria-valuemax={high}
      aria-valuenow={value}
      onDoubleClick={() => change(reset)}
      onKeyDown={(e) => {
        const k = e.key
        if (k === 'Home') {
          change(reset)
          e.preventDefault()
        }
        if (['ArrowRight', 'ArrowDown', 'ArrowLeft', 'ArrowUp'].includes(k)) {
          e.preventDefault()
          change(value + (k === 'ArrowRight' || k === 'ArrowDown' ? 2 : -2) * (reversed ? -1 : 1))
        }
      }}
      onPointerDown={(e) => {
        drag.current = e.pointerId
        e.currentTarget.setPointerCapture(e.pointerId)
        e.preventDefault()
      }}
      onPointerMove={(e) => {
        if (drag.current === e.pointerId) onChange(measure(e))
      }}
      onPointerUp={(e) => {
        if (drag.current === e.pointerId) {
          drag.current = null
          change(measure(e))
        }
      }}
      onPointerCancel={() => (drag.current = null)}
    />
  )
}
