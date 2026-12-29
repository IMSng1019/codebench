import { useEffect, useState } from 'react'
import { NotebookPen, Pencil, Plus } from 'lucide-react'
import { ApiError, post } from './api'
import { useSite } from './site'
import type { Lesson, Note } from './types'
import { dateTime, Load, Markdown, Modal, msg, useData } from './ui'

export function LessonNotes({ item, quote, close }: { item: Lesson; quote: string; close: () => void }) {
  const { lessonSaves } = useSite()
  const { data, error, refresh } = useData<{ items: Note[] }>(
    '/notebook?category=note&lesson=' + encodeURIComponent(item.id),
  )
  const [editing, edit] = useState<Note>()
  const [body, write] = useState(quote ? '> ' + quote.replaceAll('\n', '\n> ') + '\n\n' : '')
  const [sending, lock] = useState(false)
  const [message, setMessage] = useState('')
  const [conflict, setConflict] = useState(false)
  const [discard, confirmDiscard] = useState(false)
  const [saved, showSaved] = useState(false)
  const dirty = body !== (editing?.body ?? '')
  useEffect(() => {
    if (!dirty && !sending) return
    const stay = async () => {
      confirmDiscard(true)
      throw new Error('你还有一条课程笔记没有保存。')
    }
    function before(event: BeforeUnloadEvent) {
      event.preventDefault()
      event.returnValue = true
    }
    lessonSaves.add(stay)
    window.addEventListener('beforeunload', before)
    return () => {
      lessonSaves.delete(stay)
      window.removeEventListener('beforeunload', before)
    }
  }, [dirty, sending, lessonSaves])
  function requestClose() {
    if (sending) return
    if (dirty) confirmDiscard(true)
    else close()
  }
  function start(note?: Note) {
    edit(note)
    write(note?.body ?? '')
    setMessage('')
    setConflict(false)
    confirmDiscard(false)
    showSaved(false)
  }
  async function save(copy = false) {
    if (sending || !body.trim()) return
    lock(true)
    setMessage('')
    try {
      const original = copy ? undefined : editing
      await post('/notebook', {
        ...original,
        category: 'note',
        lesson: item.id,
        title: original?.title || item.title + ' · 我的理解',
        body,
      })
      start()
      showSaved(true)
      refresh()
    } catch (e) {
      if (e instanceof ApiError && e.status === 409) {
        setConflict(true)
        setMessage('另一页已经改过这条笔记。已同步的内容在下方，你可以把这份另存为新笔记。')
        refresh()
      } else setMessage(msg(e))
    } finally {
      lock(false)
    }
  }
  return (
    <Modal title={'课程笔记 · ' + item.title} onClose={requestClose}>
      <div className="stack lesson-notes">
        <p className="muted">{item.recall}</p>
        <label>
          {editing ? '编辑这条笔记' : '写给下次的自己'}
          <textarea
            autoFocus
            rows={4}
            aria-label="课程笔记正文"
            maxLength={200000}
            disabled={sending}
            onKeyDown={(event) => {
              if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') {
                event.preventDefault()
                event.stopPropagation()
                if (!event.nativeEvent.isComposing && dirty && !conflict && !discard) void save()
              }
            }}
            placeholder="用自己的话写就好，哪怕只有一句。"
            value={body}
            onChange={(e) => {
              write(e.target.value)
              showSaved(false)
            }}
          />
        </label>
        {message && (
          <p role="alert" className="danger">
            {message}
          </p>
        )}
        {discard ? (
          <div className="stack note-confirm">
            <strong>这条笔记还没保存，要放弃刚才的修改吗？</strong>
            <div className="row wrap">
              <button className="primary" onClick={() => confirmDiscard(false)}>
                继续编辑
              </button>
              <button className="negative" onClick={close}>
                放弃修改
              </button>
            </div>
          </div>
        ) : (
          <div className="row wrap">
            <button
              className="primary"
              onClick={() => save(conflict)}
              disabled={sending || !body.trim() || !dirty}
            >
              {conflict ? <Plus /> : <NotebookPen />}
              {sending ? '正在保存…' : conflict ? '另存为新笔记' : '保存笔记'}
            </button>
            {editing && (
              <button disabled={sending} onClick={() => start()}>
                取消编辑
              </button>
            )}
            <small className="muted" role="status">
              {saved ? '已保存到个人手册' : '保存后可在个人手册里找到。'}
            </small>
          </div>
        )}
        {!data ? (
          <Load error={error} retry={refresh} />
        ) : (
          data.items.map((n) => (
            <section className="lesson-note divide stack tight" key={n.id}>
              <div className="between">
                <small className="muted">{dateTime(n.updated)}</small>
                <button
                  className="link"
                  aria-label="编辑笔记"
                  disabled={dirty || sending}
                  onClick={() => start(n)}
                >
                  <Pencil />
                  编辑
                </button>
              </div>
              <Markdown text={n.body} />
            </section>
          ))
        )}
      </div>
    </Modal>
  )
}
