import { expect, it } from 'vitest'
import { readReply, visibleText } from './stream'
import type { ReplyFrame } from './types'

function stream(data: string) {
  return new ReadableStream<Uint8Array>({
    start(controller) {
      for (const n of new TextEncoder().encode(data)) controller.enqueue(new Uint8Array([n]))
      controller.close()
    },
  })
}
it('decodes split multibyte SSE and ignorable comments', async () => {
  const frames: ReplyFrame[] = []
  const raw =
    ': heartbeat\r\n\r\ndata: {"type":"start","turn":1}\r\n\r\n' +
    'data: {"type":"delta","text":"让我先看看你的变量。"}\n\n' +
    'data: {"type":"done","status":"done","turn":1}\n\n'
  const result = await readReply(stream(raw), (frame) => frames.push(frame))
  expect(frames[1]).toEqual({ type: 'delta', text: '让我先看看你的变量。' })
  expect(result.status).toBe('done')
})
it('does not turn unexpected EOF into success', async () => {
  await expect(readReply(stream('data: {"type":"start","turn":1}\n\n'), () => {})).rejects.toThrow('中断')
})
it('rejects an end frame from a different turn', async () => {
  const data = 'data: {"type":"start","turn":1}\n\ndata: {"type":"done","turn":2,"status":"done"}\n\n'
  await expect(readReply(stream(data), () => {})).rejects.toThrow('无效')
})
it('does not render intermediate patch JSON or recommendation URLs', () => {
  const clean = visibleText(
    '先算\n```cb-patch\n{"file":"main.cpp"}\n```\n## 5 推荐\nhttps://unverified.example',
  )
  expect(clean).not.toContain('main.cpp')
  expect(clean).not.toContain('unverified')
  expect(visibleText('说明\n```cb-patch\n{\n"hidden":true\n')).toBe('说明')
})
