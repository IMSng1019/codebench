import { useLayoutEffect, useRef, useState } from 'react'
import { Bookmark, BookOpen, CheckCheck, ChevronRight, Clock3, Trophy } from 'lucide-react'
import { Badge, Empty, go, Heading, Load, Modal, Query, study, useData } from './ui'
import { useSite } from './site'
import { MarkButton, progressLabel, useCourseMarks } from './CourseMarks'
import { filterLessons, type CourseFilter, type CourseView } from './learningPath'
import type { Note, Skill } from './types'

function BatchMark({
  items,
  close,
  actions,
}: {
  items: Skill[]
  close: () => void
  actions: ReturnType<typeof useCourseMarks>
}) {
  const [selected, choose] = useState(items.map((l) => l.id))
  const [error, setError] = useState('')
  async function save() {
    if (await actions.mark(selected, true)) close()
    else setError('这次没有标记成功。请检查连接或返回目录核对最新进度。')
  }
  return (
    <Modal title={'批量标记 · ' + items[0].chapter} onClose={close}>
      <div className="stack">
        <p>勾选你已经会的课。以后可以随时取消，原来的练习和小测都保留。</p>
        <div className="between">
          <span className="muted small">只列出当前筛选下未完成的课</span>
          <button
            className="link"
            onClick={() => choose(selected.length === items.length ? [] : items.map((i) => i.id))}
          >
            {selected.length === items.length ? '取消全选' : '全选'}
          </button>
        </div>
        <div className="batch-lessons">
          {items.map((item) => (
            <label className="toggle" key={item.id}>
              <input
                type="checkbox"
                checked={selected.includes(item.id)}
                onChange={(ev) =>
                  choose(ev.target.checked ? [...selected, item.id] : selected.filter((k) => k !== item.id))
                }
              />
              {item.title}
            </label>
          ))}
        </div>
        {error && (
          <p role="alert" className="danger">
            {error}
          </p>
        )}
        <div className="row wrap">
          <button onClick={close}>取消</button>
          <button className="primary push" disabled={!selected.length || actions.pending} onClick={save}>
            <CheckCheck />
            标记 {selected.length} 节为已完成
          </button>
        </div>
      </div>
    </Modal>
  )
}

export function Courses({ query }: { query?: string }) {
  const { catalog, dashboard, courseView } = useSite()
  const [view, set] = useState<CourseView>(() =>
    query ? { q: query, chapter: '', filter: 'all' } : courseView.current,
  )
  const [batch, show] = useState<Skill[]>()
  const { q, chapter, filter } = view
  const actions = useCourseMarks()
  const anchor = useRef<HTMLButtonElement>(null)
  const d = dashboard!
  const done = (id: string) => d.skills[id].lessonDone
  const lessons = catalog.lessons
  const chapters = [...new Set(lessons.map((l) => l.chapter))]
  const bookmarks = useData<{ items: Note[] }>('/notebook?category=bookmark')
  const saved = new Set(bookmarks.data?.items.filter((n) => !n.ref).map((n) => n.lesson))
  const visible = filterLessons(lessons, view, done, d.problemNames, saved)
  const completed = lessons.filter((l) => done(l.id)).length
  const filters: [CourseFilter, string][] = [
    ['all', '全部'],
    ['unfinished', '未完成'],
    ['done', '已完成'],
    ['bookmarks', '已收藏'],
  ]

  useLayoutEffect(() => {
    if (anchor.current) {
      anchor.current.scrollIntoView({ block: 'center' })
      anchor.current.focus({ preventScroll: true })
    }
  }, [filter === 'bookmarks' && !!bookmarks.data])
  function update(fields: Partial<CourseView>) {
    const next = { ...view, anchor: undefined, ...fields }
    courseView.current = next
    set(next)
  }
  function open(id: string) {
    courseView.current = { ...view, anchor: id }
    study(id)
  }
  return (
    <>
      <Heading
        title="课程与技巧"
        sub={'已完成 ' + completed + ' / ' + lessons.length + ' 节 · 可以从任意一节开始'}
      >
        <button onClick={() => go('notebook')}>
          <Bookmark />
          个人手册
        </button>
        <button
          className="primary"
          onClick={() => update({ chapter: 'ICPC 从零实战', q: '', filter: 'all' })}
        >
          <Trophy /> ICPC 从零实战
        </button>
      </Heading>
      <div className="course-search">
        <Query value={q} onChange={(q) => update({ q })} placeholder="搜课程、题名，或者说说卡在哪里" />
        <div className="row wrap">
          <small className="muted">试试</small>
          {['二分死循环', '多组数据第二组错', 'long long 还是溢出'].map((t) => (
            <button className="link" key={t} onClick={() => update({ q: t, chapter: '', filter: 'all' })}>
              {t}
            </button>
          ))}
        </div>
      </div>
      <div className="catalog-layout">
        <select
          className="chapter-select"
          value={chapter}
          onChange={(e) => update({ chapter: e.target.value })}
          aria-label="选择章节"
        >
          <option value="">全部章节</option>
          {chapters.map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
        <aside className="card chapter-list" aria-label="按章节查看">
          {['', ...chapters].map((c) => {
            const group = lessons.filter((l) => !c || l.chapter === c)
            return (
              <button
                key={c}
                className={c === chapter ? 'active' : ''}
                aria-pressed={c === chapter}
                onClick={() => update({ chapter: c })}
              >
                <span>{c || '全部课程'}</span>
                <small>
                  {group.filter((l) => done(l.id)).length}/{group.length}
                </small>
              </button>
            )
          })}
        </aside>
        <div className="stack catalog-results">
          <div className="between wrap course-tools">
            <div className="segments" role="group" aria-label="按完成情况筛选">
              {filters.map(([k, label]) => (
                <button
                  key={k}
                  className={filter === k ? 'active' : ''}
                  aria-pressed={filter === k}
                  onClick={() => update({ filter: k })}
                >
                  {label}
                </button>
              ))}
            </div>
            <div className="row tight">
              <small className="muted" role="status">
                {visible.length} 节{!q && !chapter && filter === 'all' ? ' · 已会的课可以直接标记' : ''}
              </small>
              {!!visible.length && (q || chapter || filter !== 'all') && (
                <button className="link" onClick={() => update({ chapter: '', filter: 'all', q: '' })}>
                  清除筛选
                </button>
              )}
            </div>
          </div>
          {actions.notice}
          {filter === 'bookmarks' && !bookmarks.data ? (
            <Load error={bookmarks.error} retry={bookmarks.refresh} />
          ) : (
            !visible.length && (
              <section className="card">
                <Empty>
                  {q
                    ? '没有找到匹配的课程，试试简短一点的关键词。'
                    : filter === 'bookmarks'
                      ? '这里还没有收藏。读课时点一下书签，就能在这里找到它。'
                      : filter === 'done'
                        ? '这里还没有已完成的课。可以手动标记，也可以在课内通过小测。'
                        : '这里的课都学完了，可以换个章节或做题巩固。'}
                  <button onClick={() => update({ chapter: '', q: '', filter: 'all' })}>清除筛选</button>
                </Empty>
              </section>
            )
          )}
          {chapters.map((c) => {
            const group = visible.filter((l) => l.chapter === c)
            const remaining = group.filter((l) => !done(l.id))
            if (!group.length) return null
            return (
              <section className="card chapter" key={c}>
                <div className="between wrap">
                  <div className="row">
                    <h2>{c}</h2>
                    <span className="muted small">{group.length} 节</span>
                  </div>
                  {remaining.length > 0 && (
                    <button className="link" disabled={actions.pending} onClick={() => show(remaining)}>
                      <CheckCheck />
                      批量标记
                    </button>
                  )}
                </div>
                {group.map((l) => {
                  const progress = d.skills[l.id]
                  const label = progressLabel(progress)
                  return (
                    <div key={l.id} className="course-row">
                      <button
                        ref={view.anchor === l.id ? anchor : undefined}
                        className="course-open"
                        onClick={() => open(l.id)}
                      >
                        <span className={'tile-symbol ' + (progress.lessonDone ? '' : 'blue')}>
                          <BookOpen />
                        </span>
                        <span className="grow">
                          <span className="course-name">
                            <strong>{l.title}</strong>
                            {label && label !== '已手动完成' && (
                              <Badge tone={progress.due ? 'warn' : progress.lessonDone ? 'ok' : 'info'}>
                                {label}
                              </Badge>
                            )}
                          </span>
                          <small className="muted">{l.intro}</small>
                        </span>
                        <span className="row tight muted small">
                          <Clock3 />
                          {l.minutes} 分钟
                        </span>
                        <ChevronRight />
                      </button>
                      <MarkButton id={l.id} title={l.title} progress={progress} actions={actions} />
                    </div>
                  )
                })}
              </section>
            )
          })}
        </div>
      </div>
      {batch && <BatchMark items={batch} actions={actions} close={() => show(undefined)} />}
    </>
  )
}
