import { ApiError, csrf, getActor } from '../api'
import type { Question, ReplyFrame } from './types'

const interruption = '连接已中断。已收到的部分会保留，不会自动重发。'

export async function readReply(body: ReadableStream<Uint8Array>, accept: (event: ReplyFrame) => void) {
  const reader = body.getReader()
  const decoder = new TextDecoder('utf-8', { fatal: true })
  let buffer = ''
  let turn: number | undefined
  try {
    while (true) {
      const part = await reader.read()
      if (part.done) throw new Error(interruption)
      buffer += decoder.decode(part.value, { stream: true })
      if (buffer.length > 3_000_000) throw new Error('本次回答超出接收上限。')
      let delimiter
      while ((delimiter = /\r?\n\r?\n/.exec(buffer))) {
        const raw = buffer.slice(0, delimiter.index)
        buffer = buffer.slice(delimiter.index + delimiter[0].length)
        const data = raw
          .split(/\r?\n/)
          .filter((line) => line.startsWith('data:'))
          .map((line) => line.slice(5).trimStart())
          .join('\n')
        if (!data) continue
        const event: ReplyFrame = JSON.parse(data)
        if (event.type === 'start' && !turn && Number.isSafeInteger(event.turn)) turn = event.turn
        else if (
          event.type === 'done' &&
          typeof event.status === 'string' &&
          (!turn || turn === event.turn)
        ) {
          accept(event)
          return event
        } else if (
          (event.type !== 'delta' || !turn || typeof event.text !== 'string') &&
          event.type !== 'ping'
        ) {
          throw new Error('收到无效的回答片段，已停止显示。')
        }
        accept(event)
      }
    }
  } finally {
    await reader.cancel().catch(() => {})
    reader.releaseLock()
  }
}

export async function sendApproved(
  question: Question,
  ticket: string,
  signal: AbortSignal,
  accept: (event: ReplyFrame) => void,
) {
  const headers = new Headers({
    'Content-Type': 'application/json',
    'X-CSRFToken': csrf(),
    Accept: 'text/event-stream',
  })
  const actor = getActor()
  if (actor) headers.set('X-CodeBench-Actor', String(actor))
  const response = await fetch('/api/tutor/send', {
    method: 'POST',
    credentials: 'same-origin',
    redirect: 'error',
    cache: 'no-store',
    signal,
    headers,
    body: JSON.stringify({ ...question, ticket }),
  })
  if (!response.ok) {
    const reason = await response.json().catch(() => null)
    if (response.status === 401) window.dispatchEvent(new Event('cb:expired'))
    throw new ApiError(reason?.error || interruption, response.status, reason?.code || 'server')
  }
  if (!response.body || !response.headers.get('Content-Type')?.startsWith('text/event-stream')) {
    throw new Error(interruption)
  }
  return readReply(response.body, accept)
}

export function visibleText(text: string) {
  // Action data and unchecked candidate tokens stay out of the live transcript.
  let hidden = false
  const visible: string[] = []
  for (const line of text.split('\n')) {
    if (hidden) {
      if (line.trim() === '```') hidden = false
      continue
    }
    if (/^\s*#{1,4}\s*(?:5|第五步)[.、·：:\s]/.test(line)) break
    if (/^\s*```cb-/.test(line)) {
      hidden = true
      continue
    }
    visible.push(line)
  }
  return visible.join('\n')
}
