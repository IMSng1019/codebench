import { useEffect, useRef, useState } from 'react'
import {
  ArrowLeft,
  ArrowRight,
  Bookmark,
  BookmarkCheck,
  Bot,
  ChevronLeft,
  ChevronRight,
  Clock3,
  CodeXml,
  Lightbulb,
  List,
  NotebookPen,
  Play,
  RefreshCcw,
  RotateCcw,
  Search,
  Target,
  Trophy,
} from 'lucide-react'
import { post } from './api'
import {
  Badge,
  External,
  fail,
  flash,
  go,
  Load,
  Markdown,
  Modal,
  msg,
  Query,
  study,
  useData,
  work,
} from './ui'
import { beginCheck, flushLessons, lessonName, useSite } from './site'
import { LessonShortcuts, useLessonDraft } from './LessonDraft'
import { LessonNotes } from './LessonNotes'
import { CourseSummary, MarkButton, useCourseMarks } from './CourseMarks'
import { adjacentLessons, filterLessons } from './learningPath'
import { Teacher } from './tutor'
import { Diagnostic } from './Diagnostic'
import type { BinaryState, Lesson, LessonSection, Note, PrefixState, Quiz } from './types'
import './courses.css'

function BookmarkButton({ id }: { id: string }) {
  const data = useData<{ items: Note[] }>('/notebook?category=bookmark')
  const saved = data.data?.items.find((n) => n.lesson === id && !n.ref)
  async function toggle() {
    await post(
      '/notebook',
      saved
        ? { id: saved.id, version: saved.version, delete: true }
        : { category: 'bookmark', title: id, lesson: id },
    )
    flash(saved ? '已取消收藏' : '已加入个人手册')
    data.refresh()
  }
  return (
    <button
      className="ghost bookmark-button"
      aria-label={saved ? '已收藏' : '收藏'}
      aria-pressed={!!saved}
      title={saved ? '取消收藏' : '收藏到个人手册'}
      onClick={() => toggle().catch(fail)}
    >
      {saved ? <BookmarkCheck /> : <Bookmark />}
      <span>{saved ? '已收藏' : '收藏'}</span>
    </button>
  )
}

export { Courses } from './CourseCatalog'

type Answer = { correct: boolean; explanation: string; answer?: number; selected?: number }
export function CheckQuestion({
  quiz,
  id,
  kind = 'lesson',
  initial,
  attempt,
  independent = false,
  finish,
  onAnswer,
}: {
  quiz: Quiz
  id: string
  kind?: 'lesson' | 'problem'
  initial?: Answer | null
  attempt?: number | null
  independent?: boolean
  finish?: () => void
  onAnswer?: (result: Answer) => void
}) {
  const { reload } = useSite()
  const [selected, pick] = useState<number | undefined>(initial?.selected),
    [answer, reply] = useState<Answer | undefined>(initial ?? undefined)
  const [busy, setBusy] = useState(false)
  const locked = !!answer && (answer.correct || independent)
  async function check() {
    setBusy(true)
    try {
      const result = await post<Answer>('/quiz', {
        kind,
        ref: id,
        answer: selected,
        attempt: attempt ?? undefined,
      })
      reply(result)
      onAnswer?.(result)
      reload()
    } catch (e) {
      fail(e)
    } finally {
      setBusy(false)
    }
  }
  return (
    <div className="question stack">
      <strong>{quiz.question}</strong>
      {independent && <small className="muted">独立检测只能作答一次，确认后交卷才能看解析。</small>}
      {quiz.options.map((item, i) => (
        <button
          key={i}
          className={selected === i ? 'selected' : ''}
          disabled={busy || locked}
          aria-pressed={selected === i}
          onClick={() => {
            pick(i)
            reply(undefined)
          }}
        >
          <span>{String.fromCharCode(65 + i)}</span>
          {item}
        </button>
      ))}
      <div className="row wrap">
        {answer ? (
          <p role="status" className={answer.correct ? 'accent' : 'danger'}>
            {answer.correct ? '回答正确。' : independent ? '这次没选对。' : '再想一想。'}
            {answer.explanation}
          </p>
        ) : null}
        {!answer && (
          <button className="primary" disabled={busy || selected === undefined} onClick={check}>
            {independent ? '确认作答' : '检查答案'}
          </button>
        )}
        {answer && !locked && (
          <button
            onClick={() => {
              pick(undefined)
              reply(undefined)
            }}
          >
            再试一次
          </button>
        )}
        {answer && finish && (
          <button className={locked ? 'primary' : 'ghost'} onClick={finish}>
            {independent ? '交卷与复盘' : '记录思路与复盘'}
            <ArrowRight />
          </button>
        )}
      </div>
    </div>
  )
}

function PrefixDemo({ value, change }: { value?: PrefixState; change: (demo: PrefixState) => void }) {
  const { left, right, pos } = value ?? { left: 2, right: 4, pos: 0 }
  const step = (pos: number) => change({ left, right, pos })
  const terms = [0, 3, -2, 5, 4],
    sums = [0, 3, 1, 6, 10]
  return (
    <div className="stack prefix-demo" tabIndex={-1} data-section="demo">
      <div className="row wrap">
        <strong>选择闭区间</strong>
        <label className="toggle">
          左端
          <select
            aria-label="区间左端点"
            value={left}
            onChange={(e) => change({ left: +e.target.value, right, pos })}
          >
            {[1, 2, 3, 4].map((k) => (
              <option key={k} disabled={k > right}>
                {k}
              </option>
            ))}
          </select>
        </label>
        <label className="toggle">
          右端
          <select
            aria-label="区间右端点"
            value={right}
            onChange={(e) => change({ left, right: +e.target.value, pos })}
          >
            {[1, 2, 3, 4].map((k) => (
              <option key={k} disabled={k < left}>
                {k}
              </option>
            ))}
          </select>
        </label>
      </div>
      {['第 i 天', '当日变化', '前缀 s[i]'].map((label, row) => (
        <div className="prefix-line" key={label}>
          <small>{label}</small>
          {terms.map((v, i) => (
            <div
              key={i}
              className={
                row === 2 && (i === left - 1 || i === right)
                  ? 'edge'
                  : i >= left && i <= right
                    ? 'inside'
                    : ''
              }
            >
              {row === 2 ? (i <= pos ? sums[i] : '?') : row === 1 ? (i ? v : '—') : i}
            </div>
          ))}
        </div>
      ))}
      <p role="status" className="demo-guide">
        {pos === 0
          ? '还没开始借还时，总数是 0，把它放在第 0 格。'
          : '第 ' +
            pos +
            ' 天，' +
            (terms[pos] < 0 ? '还了 ' + -terms[pos] : '借出 ' + terms[pos]) +
            ' 本，累计 ' +
            sums[pos - 1] +
            (terms[pos] < 0 ? ' − ' : ' + ') +
            Math.abs(terms[pos]) +
            ' = ' +
            sums[pos] +
            ' 本。'}
        {pos >= right &&
          (left === 1
            ? '从第 1 天开始，前面没有要扣掉的数。'
            : '只看第 ' + left + ' 到第 ' + right + ' 天，要减去前 ' + (left - 1) + ' 天的总数。')}
      </p>
      <div className="between wrap">
        <em>
          {pos < right
            ? '再算 ' + (right - pos) + ' 格就能回答。'
            : sums[right] + ' − ' + sums[left - 1] + ' = ' + (sums[right] - sums[left - 1])}
        </em>
        <div className="row tight">
          <button className="icon" disabled={!pos} onClick={() => step(0)} aria-label="重置前缀">
            <RotateCcw />
          </button>
          <button disabled={!pos} onClick={() => step(pos - 1)}>
            上一步
          </button>
          <button disabled={pos === 4} onClick={() => step(pos + 1)}>
            算下一格
          </button>
        </div>
      </div>
    </div>
  )
}

function BinaryDemo({ value, change }: { value?: BinaryState; change: (demo: BinaryState) => void }) {
  const { target, last, pos } = value ?? { target: 2, last: false, pos: 0 }
  const step = (pos: number) => change({ target, last, pos })
  const a = [1, 2, 2, 2, 5],
    steps: { lo: number; hi: number; mid: number; ok: boolean }[] = []
  let lo = 0,
    hi = a.length
  while (lo < hi) {
    const mid = Math.floor((lo + hi) / 2),
      ok = last ? a[mid] > target : a[mid] >= target
    steps.push({ lo, hi, mid, ok })
    if (ok) hi = mid
    else lo = mid + 1
  }
  const state = steps[pos],
    ans = last ? lo : lo + 1
  return (
    <div className="stack prefix-demo binary-demo" tabIndex={-1} data-section="demo">
      <div className="row wrap">
        <select
          aria-label="二分条件"
          value={last ? 'last' : 'first'}
          onChange={(e) => {
            change({ target, last: e.target.value === 'last', pos: 0 })
          }}
        >
          <option value="first">第一个 ≥ x 的位置</option>
          <option value="last">最后一个 ≤ x 的位置</option>
        </select>
        <label className="toggle">
          x
          <select
            aria-label="查找的数"
            value={target}
            onChange={(e) => {
              change({ target: +e.target.value, last, pos: 0 })
            }}
          >
            {[0, 1, 2, 3, 5, 6].map((n) => (
              <option key={n}>{n}</option>
            ))}
          </select>
        </label>
      </div>
      <div className="prefix-line">
        <small>位置</small>
        {a.map((_, i) => (
          <small key={i}>{i + 1}</small>
        ))}
      </div>
      <div className="prefix-line">
        <small>数值</small>
        {a.map((v, i) => (
          <div
            key={i}
            className={
              state
                ? i === state.mid
                  ? 'edge'
                  : i >= state.lo && i < state.hi
                    ? 'inside'
                    : ''
                : i === ans - 1
                  ? 'edge'
                  : ''
            }
          >
            {v}
          </div>
        ))}
      </div>
      <p role="status" className="demo-guide">
        {state
          ? '第 ' +
            (pos + 1) +
            ' 步，在 [' +
            (state.lo + 1) +
            ', ' +
            (state.hi + 1) +
            '] 里找第一个 ' +
            (last ? '大于 ' : '不小于 ') +
            target +
            ' 的位置。第 ' +
            (state.mid + 1) +
            ' 个数是 ' +
            a[state.mid] +
            '，' +
            (state.ok ? '符合条件。先把它留作答案，再向左找。' : '不符合，连同它左边的数一起排除。')
          : ans >= 1 && ans <= a.length
            ? (last ? '最后一个不大于 ' : '第一个不小于 ') +
              target +
              ' 的位置是 ' +
              ans +
              '，这里的数是 ' +
              a[ans - 1] +
              '。'
            : '没有满足条件的元素。'}
      </p>
      <small className="muted">
        位置 6 表示越过末尾，不读取它的值。
        {last ? '查找最后一个不大于 x 的位置时，把首个大于 x 的位置减 1。' : ''}
      </small>
      <div className="row tight wrap">
        <button onClick={() => step(0)}>重置</button>
        <button disabled={!pos} onClick={() => step(pos - 1)}>
          上一步
        </button>
        <button disabled={!state} onClick={() => step(pos + 1)}>
          下一步
        </button>
      </div>
    </div>
  )
}

function Trace({ item, pos, set }: { item: Lesson; pos: number; set: (n: number) => void }) {
  const { columns, rows } = item.trace
  return (
    <div className="trace stack" tabIndex={-1} data-section="trace">
      <div className="between wrap">
        <strong>跟踪关键状态</strong>
        <div className="row tight">
          <small className="muted">
            {pos} / {rows.length}
          </small>
          <button className="icon" onClick={() => set(0)} aria-label="重置步骤">
            <RefreshCcw />
          </button>
          <button className="icon" disabled={!pos} onClick={() => set(pos - 1)} aria-label="后退">
            <ChevronLeft />
          </button>
          <button className="small" disabled={pos >= rows.length} onClick={() => set(pos + 1)}>
            前进 <ChevronRight />
          </button>
        </div>
      </div>
      <div className="scroll-x">
        <table>
          <thead>
            <tr>
              {columns.map((c, i) => (
                <th key={i}>{c}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.slice(0, pos).map((r, i) => (
              <tr key={i} className={i === pos - 1 ? 'highlight' : ''}>
                {r.map((cell, j) => (
                  <td key={j}>{cell}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!pos && <small className="muted">点「前进」查看第一步，先预测变量会怎样变化。</small>}
    </div>
  )
}

export function LessonBody({
  item,
  onLesson,
  onExample,
  onQuiz,
  compact = false,
}: {
  item: Lesson
  onLesson: (id: string) => void
  onExample: () => void
  onQuiz?: () => void
  compact?: boolean
}) {
  const { catalog } = useSite()
  const [reveal, show] = useState(false)
  const [quote, note] = useState<string>()
  const { draft, change, status, warning } = useLessonDraft(item)
  const [selected, setSelected] = useState('')
  const [ask, question] = useState(false)
  const [checked, setCheck] = useState(item.completed)
  const root = useRef<HTMLElement>(null)
  const jump = (section: LessonSection) => {
    const target = root.current?.querySelector<HTMLElement>('[data-section="' + section + '"]')
    if (!target) return
    target.scrollIntoView({ block: 'start' })
    target.focus({ preventScroll: true })
    if (section !== draft.section) change({ section })
  }
  return (
    <article
      className={'lesson-body stack' + (compact ? ' mini' : '')}
      ref={root}
      onMouseUp={() => setSelected(window.getSelection()?.toString().trim().slice(0, 3000) || '')}
    >
      <div className="row wrap lesson-meta">
        <div className="row">
          <Badge tone="ok">{item.chapter}</Badge>
          <small className="muted row tight">
            <Clock3 />
            {item.minutes} 分钟
          </small>
        </div>
        <div className="row actions push">
          <button className="link" onClick={() => note(selected)}>
            <NotebookPen />
            {selected ? '记下选段' : '课程笔记'}
          </button>
          <button className="link" onClick={() => question(true)}>
            <Bot />
            {selected ? '问选中段落' : '问 AI 老师'}
          </button>
        </div>
      </div>
      <header>
        <h1>{item.title}</h1>
        <p>{item.intro}</p>
        <LessonShortcuts item={item} jump={jump} />
      </header>
      {item.prerequisites.length > 0 && (
        <div className="row wrap tight">
          <small className="muted">需要时回顾</small>
          {item.prerequisites.map((s) => (
            <button key={s} className="small" onClick={() => onLesson(s)}>
              {lessonName(catalog, s)}
            </button>
          ))}
        </div>
      )}
      <section className="predict stack" tabIndex={-1} data-section="start">
        <div className="row accent wrap">
          <Lightbulb />
          <strong>先想一想</strong>
          {status}
        </div>
        <Markdown text={item.prediction} />
        <textarea
          value={draft.prediction || ''}
          maxLength={1000}
          rows={2}
          aria-label="我的手算和思路"
          placeholder="写下预测或思路，哪怕只有一个数字也可以。"
          onChange={(e) => change({ prediction: e.target.value, section: 'start' })}
        />
        {warning}
        <div>
          <button onClick={() => show(!reveal)}>
            {reveal ? '收起解答' : '核对我的思路'}
            <ChevronRight />
          </button>
        </div>
        {reveal && <Markdown text={item.predictionAnswer} />}
      </section>
      {item.id === 'prefix' && (
        <PrefixDemo
          value={draft.demo && 'left' in draft.demo ? draft.demo : undefined}
          change={(demo) => change({ demo, section: 'demo' })}
        />
      )}
      {item.id === 'binary' && (
        <BinaryDemo
          value={draft.demo && 'target' in draft.demo ? draft.demo : undefined}
          change={(demo) => change({ demo, section: 'demo' })}
        />
      )}
      <h2 tabIndex={-1} data-section="steps">
        从小例子开始推导
      </h2>
      {item.steps.map((p, i) => (
        <div key={i} className="reason-step">
          <span>{i + 1}</span>
          <Markdown text={p} />
        </div>
      ))}
      <Trace item={item} pos={draft.step || 0} set={(step) => change({ step, section: 'trace' })} />
      <h2 tabIndex={-1} data-section="proof">
        为什么成立
      </h2>
      <Markdown text={item.proof} />
      <h3>代价与适用条件</h3>
      <p>{item.scope}</p>
      <Markdown text={item.complexity} />
      <div className="pitfall stack tight">
        <strong>容易出错的地方</strong>
        <Markdown text={item.pitfall} />
      </div>
      {item.offline && (
        <details>
          <summary>关掉工具后怎么练</summary>
          <Markdown text={item.offline} />
        </details>
      )}
      {item.hasCode && (
        <div className="row wrap">
          <button onClick={onExample}>
            <CodeXml />
            打开带注释的示例副本
          </button>
          <small className="muted">示例会单独打开，原稿保留。这次练习会记为看过参考代码。</small>
        </div>
      )}
      <h2 className="row" tabIndex={-1} data-section="quiz">
        课后小测 {checked && <Badge tone="ok">已通过</Badge>}
      </h2>
      <CheckQuestion
        id={item.id}
        quiz={item.quiz}
        onAnswer={(r) => {
          setCheck(r.correct || checked)
          if (r.correct) onQuiz?.()
        }}
      />
      <div className="row wrap">
        <button className="primary" onClick={() => work(item.guided)}>
          <Play />
          练习 · {item.guidedTitle}
        </button>
        {item.id.startsWith('icpc-') && (
          <button onClick={() => go('contest')}>
            <Trophy />
            限时模拟
          </button>
        )}
        {['icpc-4', 'icpc-5', 'icpc-6', 'icpc-7', 'counterexample', 'debugging', 'prefix'].includes(
          item.id,
        ) && <button onClick={() => go('work', 'lab', 'multi')}>动手对拍</button>}
      </div>
      <section className="takeaway stack tight">
        <strong className="accent">合上这页，还能说清楚吗？</strong>
        <p>{item.recall}</p>
        <div>
          <button className="link" onClick={() => note('')}>
            <NotebookPen />
            写下我的理解
          </button>
        </div>
      </section>
      <footer className="stack divide">
        <div className="row wrap">
          {item.reading.map((l) => (
            <External key={l.url} url={l.url}>
              {l.title}
            </External>
          ))}
        </div>
        <small className="muted">
          {item.source} · 第 {item.version} 版
        </small>
      </footer>
      {quote !== undefined && <LessonNotes item={item} quote={quote} close={() => note(undefined)} />}
      {ask && (
        <Modal title="AI 老师" onClose={() => question(false)} wide>
          <div className="teacher-frame">
            <Teacher
              scope="lesson"
              subject={item.id}
              title={item.title}
              selection={selected}
              onLesson={onLesson}
              onProblem={work}
            />
          </div>
        </Modal>
      )}
    </article>
  )
}

export function useLesson(id: string, remember = true) {
  const [lesson, set] = useState<Lesson>()
  const [error, issue] = useState('')
  const { reload } = useSite()
  useEffect(() => {
    let active = true
    set(undefined)
    issue('')
    if (id)
      post<Lesson>('/lesson', { ref: id, remember })
        .then((value) => {
          if (active) {
            set(value)
            if (remember) reload()
          }
        })
        .catch((e) => active && issue(msg(e)))
    return () => {
      active = false
    }
  }, [id, remember, reload])
  return { lesson, error }
}

function LessonPicker({ active, close }: { active: string; close: () => void }) {
  const { catalog, dashboard } = useSite()
  const [q, search] = useState('')
  const done = (id: string) => dashboard!.skills[id].lessonDone
  const rows = filterLessons(
    catalog.lessons,
    { q, chapter: '', filter: 'all' },
    done,
    dashboard!.problemNames,
  )
  const chapters = [...new Set(rows.map((l) => l.chapter))]
  return (
    <Modal title="选一节想学的课" onClose={close}>
      <div className="stack">
        <Query value={q} onChange={search} placeholder="按课程、题名或关键词查找" />
        <div className="lesson-picker">
          {!rows.length && <p className="muted">没找到这节课，试试另一个关键词。</p>}
          {chapters.map((chapter) => (
            <section key={chapter}>
              <h3>{chapter}</h3>
              {rows
                .filter((l) => l.chapter === chapter)
                .map((l) => (
                  <button
                    key={l.id}
                    aria-current={l.id === active ? 'page' : undefined}
                    className={'ghost ' + (active === l.id ? 'selected' : '')}
                    onClick={() => {
                      close()
                      if (l.id !== active) study(l.id)
                    }}
                  >
                    <span className="grow">{l.title}</span>
                    {l.id === active ? (
                      <Badge>正在读</Badge>
                    ) : done(l.id) ? (
                      <Badge tone="ok">已完成</Badge>
                    ) : null}
                    <ChevronRight />
                  </button>
                ))}
            </section>
          ))}
        </div>
      </div>
    </Modal>
  )
}

export function Reader({ id, focus }: { id: string; focus?: string }) {
  const { dashboard, catalog, lessonSaves } = useSite()
  const { lesson: item, error } = useLesson(id)
  const [extra, lookup] = useState('')
  const [picking, pick] = useState(false)
  const actions = useCourseMarks()
  const more = useLesson(extra, false)
  if (!item || !dashboard) return <Load error={error} />
  const [cause, attempt] = focus?.split('~') || []
  const progress = dashboard.skills[id]
  const next = item.variants.find((k) => !dashboard.seen.includes(k))
  const example = (l: Lesson) => go('work', l.guided, 'example')
  const done = (k: string) => dashboard.skills[k].lessonDone
  const { previous, next: following, unfinished } = adjacentLessons(catalog.lessons, id, done)
  const chapter = catalog.lessons.filter((l) => l.chapter === item.chapter)
  const count = chapter.filter((l) => done(l.id)).length
  const related = catalog.lessons
    .filter((l) => l.prerequisites.includes(id) && l.id !== following?.id)
    .slice(0, 4)
  async function advance() {
    await flushLessons(lessonSaves)
    if (!progress.lessonDone && !(await actions.mark([id], true))) return
    if (unfinished) study(unfinished.id)
    else go('courses')
  }
  return (
    <>
      <div className="between read-bar">
        <div className="row tight">
          <button className="text return-catalog" aria-label="返回课程与技巧" onClick={() => go('courses')}>
            <ArrowLeft />
            <span>课程与技巧</span>
          </button>
          <button className="ghost pick-course" onClick={() => pick(true)}>
            <List />
            选课
          </button>
        </div>
        <div className="row tight">
          <BookmarkButton id={id} />
          <MarkButton id={id} progress={progress} actions={actions} />
          {previous && (
            <button
              className="read-prev"
              aria-label="上一节"
              title={previous.title}
              onClick={() => study(previous.id)}
            >
              <ChevronLeft />
              <span>上一节</span>
            </button>
          )}
          {following && (
            <button
              className="read-next"
              aria-label="下一节"
              title={'直接看「' + following.title + '」，不改变本课进度'}
              onClick={() => study(following.id)}
            >
              <span>下一节</span>
              <ChevronRight />
            </button>
          )}
        </div>
      </div>
      <div className="split-page">
        <section className="card reader">
          {cause && catalog.causes[cause] && (
            <Diagnostic cause={cause} attempt={attempt ? Number(attempt) : undefined} />
          )}
          <LessonBody item={item} onLesson={lookup} onExample={() => example(item)} />
          <div className="lesson-end between wrap">
            <div className="grow">
              <small className="muted">{unfinished ? '下一节未完成的课' : '已经读到目录末尾'}</small>
              <h3>{unfinished?.title || '回到目录，选一节想重看的课'}</h3>
              {progress.lessonDone ? (
                <CourseSummary progress={progress} />
              ) : (
                <p className="small muted">完成只记课程进度，不影响做题成绩。</p>
              )}
            </div>
            <button className="primary" onClick={() => advance().catch(fail)} disabled={actions.pending}>
              {progress.lessonDone
                ? unfinished
                  ? '接着学'
                  : '返回目录'
                : unfinished
                  ? '完成并继续'
                  : '完成并返回目录'}
              <ArrowRight />
            </button>
          </div>
        </section>
        <aside className="stack read-aside">
          <section className="card stack chapter-where">
            <div className="between">
              <h2>本章进度</h2>
              <small className="muted">
                {count} / {chapter.length} 节
              </small>
            </div>
            <progress value={count} max={chapter.length} aria-label="本章已完成" />
            {progress.lessonDone ? (
              <CourseSummary progress={progress} />
            ) : (
              <p className="muted">已经会了？可以直接标为完成，也可以只往后翻。小测和练习都留着。</p>
            )}
            {following && (
              <button className="read-after" onClick={() => study(following.id)}>
                <span className="grow">
                  <small>下一节</small>
                  {following.title}
                </span>
                <ArrowRight />
              </button>
            )}
          </section>
          <div className="card stack">
            <div className="section-head">
              <h2>动手练习</h2>
              <Target />
            </div>
            <p className="muted">想边看边练，就从下面这题开始。也可以直接挑战一道没有提示的新题。</p>
            <button className="primary" onClick={() => work(item.guided)}>
              <Play />
              {item.guidedTitle}
            </button>
            {next ? (
              <button
                onClick={() =>
                  flushLessons(lessonSaves)
                    .then(() => beginCheck(next))
                    .catch(fail)
                }
              >
                我真的会了吗 <ArrowRight />
              </button>
            ) : (
              <p className="muted">本课的新题都见过了，可以去复盘页挑一道重做。</p>
            )}
            <button className="link" onClick={() => go('map', id)}>
              查看学习记录与自评
            </button>
          </div>
          <div className="card stack">
            {related.length > 0 && <h3>还可以接着学</h3>}
            {related.map((l) => (
              <button className="link" key={l.id} onClick={() => study(l.id)}>
                {l.title}
                <ChevronRight className="push" />
              </button>
            ))}
            <button onClick={() => go('bank', id)}>
              <Search />
              相关练习与拓展题
            </button>
          </div>
        </aside>
      </div>
      {picking && <LessonPicker active={id} close={() => pick(false)} />}
      {extra && (
        <Modal
          title="先修速查"
          wide
          onClose={() =>
            flushLessons(lessonSaves)
              .then(() => lookup(''))
              .catch(fail)
          }
        >
          {more.lesson && more.lesson.id === extra ? (
            <>
              <div className="between preview-tools">
                <button className="link" onClick={() => study(extra)}>
                  打开完整课程
                  <ArrowRight />
                </button>
                <MarkButton id={extra} progress={dashboard.skills[extra]} actions={actions} />
              </div>
              <LessonBody
                key={extra}
                item={more.lesson}
                onLesson={(ref) =>
                  flushLessons(lessonSaves)
                    .then(() => lookup(ref))
                    .catch(fail)
                }
                onExample={() => example(more.lesson!)}
              />
            </>
          ) : (
            <Load error={more.error} />
          )}
        </Modal>
      )}
    </>
  )
}
