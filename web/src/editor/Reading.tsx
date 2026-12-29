import { useEffect, useRef, useState, type RefObject } from 'react'
import {
  ArrowLeft,
  BookOpen,
  Bot,
  ClipboardPlus,
  FilePenLine,
  Globe,
  Lightbulb,
  Maximize2,
  Minimize2,
  NotebookPen,
  PanelRightOpen,
  Plus,
  ScrollText,
  X,
} from 'lucide-react'
import { api, post } from '../api'
import { platform, StatementEditor } from '../Bank'
import { problemUrl } from '../original'
import { CheckQuestion, LessonBody, useLesson } from '../Courses'
import { MarkButton, useCourseMarks } from '../CourseMarks'
import { Notes, SolutionView } from '../Review'
import { useSite, lessonName, flushLessons } from '../site'
import { Badge, CopyButton, Empty, External, fail, flash, Load, Markdown, Modal, useData } from '../ui'
import type { Dashboard, Note } from '../types'
import { Teacher, type Material } from '../tutor'
import type { RunPanelRef, TestCase } from '../runs'
import type { ProjectController } from './useProject'
import type { FileTool } from './FileTools'
import { Divider } from './Divider'

export type AskRequest = { selection?: string; material?: Material }
export type ReadProps = {
  c: ProjectController
  run: RefObject<RunPanelRef | null>
  jump: (file: string, line: number, column?: number) => void
  ask?: AskRequest
  closeAsk: () => void
  request: (value: AskRequest) => void
  show: (t: FileTool) => void
  lesson: string
  see: (id: string) => void
  complete: () => void
  onQuiz: (correct: boolean) => void
  assistance: () => void
  expand: () => void
  openAfterSave: (id: string, extra?: string) => void
}

function Samples({ list, add }: { list: TestCase[]; add: (cases: TestCase[]) => void }) {
  if (!list.length) return null
  return (
    <section className="samples-section stack">
      <div className="between">
        <h3>样例</h3>
        <button className="text" onClick={() => add(list)}>
          <ClipboardPlus />
          全部加入自测
        </button>
      </div>
      {list.map((s, i) => (
        <div key={i} className="sample-unit">
          <div className="between">
            <strong>{s.name}</strong>
            <button className="link" onClick={() => add([s])}>
              <Plus />
              加入自测
            </button>
          </div>
          <div className="sample-io">
            <div>
              <div className="between">
                <small>输入</small>
                <CopyButton text={s.input} />
              </div>
              <pre>{s.input}</pre>
            </div>
            <div>
              <div className="between">
                <small>输出</small>
                {s.expected != null && <CopyButton text={s.expected} />}
              </div>
              <pre>{s.expected ?? '未提供'}</pre>
            </div>
          </div>
          {s.explanation && <p className="muted">{s.explanation}</p>}
        </div>
      ))}
    </section>
  )
}

function CoursePane({
  id,
  see,
  close,
  openAfterSave,
}: {
  id: string
  see: (id: string) => void
  close: () => void
  openAfterSave: (id: string, extra?: string) => void
}) {
  const { catalog } = useSite()
  const { lesson, error } = useLesson(id, false)
  const progress = useData<Dashboard>(id ? '/dashboard?compact=1' : null)
  const actions = useCourseMarks(progress.data, progress.refresh)
  const [q, type] = useState('')
  return (
    <div className="stack">
      <div className="between wrap">
        <button className="link" onClick={close}>
          <ArrowLeft />
          回到原题
        </button>
        <button className="text" onClick={() => see('')}>
          全部课程
        </button>
        {id && progress.data?.skills[id] && (
          <MarkButton id={id} progress={progress.data.skills[id]} actions={actions} />
        )}
      </div>
      {id && progress.error && <button onClick={progress.refresh}>重新加载课程进度</button>}
      {id ? (
        lesson?.id === id ? (
          <LessonBody
            key={id}
            item={lesson}
            onQuiz={progress.refresh}
            onLesson={see}
            compact
            onExample={() => openAfterSave(lesson.guided, 'example')}
          />
        ) : (
          <Load error={error} />
        )
      ) : (
        <>
          <input
            type="search"
            aria-label="搜索站内课程"
            placeholder="搜索课程、症状…"
            value={q}
            onChange={(e) => type(e.target.value)}
          />
          {catalog.lessons
            .filter((l) =>
              [l.title, l.chapter, ...l.keywords].join(' ').toLowerCase().includes(q.toLowerCase()),
            )
            .map((l) => (
              <button key={l.id} className="link" onClick={() => see(l.id)}>
                {l.title}
              </button>
            ))}
        </>
      )}
    </div>
  )
}

const issues = [
  ['reading', '读不懂'],
  ['idea', '想不到'],
  ['proof', '不会证明'],
  ['implementation', '写不出'],
  ['boundary', '过不了样例'],
  ['testing', '不确定'],
] as const
function Stuck({ c, see, close }: { c: ProjectController; see: (id: string) => void; close: () => void }) {
  const { catalog } = useSite()
  const p = c.data.problem
  const [note, set] = useState<{ lesson: string; title: string; text: string }>()
  async function click(cause: string) {
    if (p.id === 'cooling' && cause === 'boundary') cause = 'adjacent'
    if (p.id === 'library' && cause === 'boundary') cause = 'overflow'
    if (p.lesson === 'binary' && cause === 'boundary') cause = 'right'
    if (p.lesson === 'binary-answer' && cause === 'proof') cause = 'monotonicity'
    if (p.platform === 'local') set(await post('/help', { ref: p.id, kind: 'stuck', cause }))
    else {
      const remedy: Record<string, string> = {
        reading: 'modeling',
        idea: 'modeling',
        proof: 'invariants',
        implementation: 'debugging',
        boundary: 'indices',
        testing: 'counterexample',
      }
      const target = catalog.lessons.find((s) => s.id === remedy[cause])!
      await post('/help/context', { ref: p.id, level: 2, source: 'stuck' })
      set({ lesson: target.id, title: target.title, text: target.scope })
    }
  }
  return (
    <Modal title="我卡住了" onClose={close}>
      <div className="stack">
        <p className="muted">先用一个小问题定位卡点。查看短提示会记入本次练习。</p>
        <div className="form-grid">
          {issues.map(([k, t]) => (
            <button key={k} onClick={() => click(k).catch(fail)}>
              {t}
            </button>
          ))}
        </div>
        {note && (
          <div className="predict stack">
            <strong>{note.title}</strong>
            <p>{note.text}</p>
            <div className="row wrap">
              <button
                onClick={() => {
                  see(note.lesson)
                  close()
                }}
              >
                补学 · {lessonName(catalog, note.lesson)}
              </button>
              {p.id === 'cooling' && (
                <button onClick={() => click('transform').catch(fail)}>不会构造计数数组</button>
              )}
              <button className="link" onClick={close}>
                回原题试试
              </button>
            </div>
          </div>
        )}
      </div>
    </Modal>
  )
}

export function Reading({
  c,
  run,
  jump,
  ask,
  closeAsk,
  request,
  show,
  lesson,
  see,
  complete,
  onQuiz,
  assistance,
  expand,
  openAfterSave,
}: ReadProps) {
  const { catalog, user, preferences, lessonSaves } = useSite()
  const { snapshot: s, problem: p, contest, independent } = c.data
  const [tab, choose] = useState<'question' | 'course' | 'notes'>('question')
  const [form, setForm] = useState(false),
    [stuck, help] = useState(false),
    [selection, select] = useState('')
  const [hints, reveal] = useState<string[]>([])
  const [height, resize] = useState(user.prefs.teacher || 53)
  const [aiMode, display] = useState<'bottom' | 'full' | 'side'>('bottom')
  const [notes, list] = useState<Note[]>([])
  const split = useRef<HTMLDivElement>(null)
  const section = useRef<HTMLDivElement>(null)
  const local = p.platform === 'local'
  const allowed = !contest && !independent
  const original = problemUrl(p)
  const canEmbed =
    allowed &&
    original &&
    p.platform === 'luogu' &&
    new URL(original).origin !== location.origin &&
    'credentialless' in HTMLIFrameElement.prototype
  const [readingUrl, setReadingUrl] = useState('')
  const showOriginal = canEmbed && readingUrl === original
  const opener = useRef<HTMLButtonElement>(null)
  const courseId = lesson === '__all__' ? '' : lesson || p.lesson || p.skills?.[0] || ''
  useEffect(() => {
    if (lesson) {
      choose('course')
      if (allowed) post('/help/context', { ref: p.id, source: 'course', level: 2 }).catch(fail)
    }
  }, [lesson])
  useEffect(() => {
    if (ask && allowed)
      api<{ items: Note[] }>('/notebook?ref=' + encodeURIComponent(p.id))
        .then((v) => list(v.items))
        .catch(fail)
  }, [ask])
  const parts: Material[] = [
    {
      kind: 'statement',
      label: original && !p.revision ? '题名（不含原站网页）' : '题面、输入输出与范围',
      text: [p.title, p.statement, p.input, p.output, p.constraints].filter(Boolean).join('\n'),
    },
    ...p.samples.map((row) => ({
      kind: 'statement' as const,
      label: row.name,
      text: row.input + '\n预期输出\n' + (row.expected ?? '未提供'),
    })),
    ...notes
      .slice(0, 4)
      .map((n) => ({ kind: 'notes' as const, label: '个人笔记 · ' + n.title, text: n.body })),
    ...(ask?.material ? [ask.material] : []),
  ]
  function cases(items: TestCase[]) {
    if (c.data.snapshot.cases.length + items.length > 64) {
      flash('用例数量上限为 64 组。', 'error')
      return
    }
    const next = items.map((v, i) => ({ ...v, name: v.name + ' · 副本 ' + (s.cases.length + i + 1) }))
    c.update({ cases: [...s.cases, ...next] })
    expand()
    setTimeout(() => run.current?.jumpCase(next[0].name), 20)
    flash('已加入自定义用例')
  }
  function changeTab(next: typeof tab) {
    if (!allowed && next !== 'question') return assistance()
    if (tab === 'course' && next !== 'course') {
      flushLessons(lessonSaves)
        .then(() => choose(next))
        .catch(fail)
      return
    }
    if (next === 'course' && local)
      post('/help/context', { ref: p.id, level: 2, source: 'course' }).catch(fail)
    choose(next)
  }
  const startEdit = async () => {
    await c.save()
    setForm(true)
  }
  const hint = async () => {
    const data = await post<{ text: string }>('/help', { kind: 'hint', ref: p.id, level: hints.length + 1 })
    reveal([...hints, data.text])
  }
  function aid() {
    if (independent) {
      assistance()
      return
    }
    if (ask) closeAsk()
    else request({ selection })
  }
  return (
    <div className={'reading ' + (ask ? 'with-ai ai-' + aiMode : '')} ref={split}>
      <div className="read-tabs bar-tabs">
        <button className={tab === 'question' ? 'active' : ''} onClick={() => changeTab('question')}>
          <ScrollText />
          题面
        </button>
        {allowed && (
          <button className={tab === 'course' ? 'active' : ''} onClick={() => changeTab('course')}>
            <BookOpen />
            课程
          </button>
        )}
        {!contest && (
          <button className={ask ? 'active ai-tab' : 'ai-tab'} onClick={aid}>
            <Bot />
            AI 老师
          </button>
        )}
        {allowed && (
          <button className={tab === 'notes' ? 'active' : ''} onClick={() => changeTab('notes')}>
            <NotebookPen />
            笔记
          </button>
        )}
        {!contest && (
          <button className="push" onClick={() => (independent ? assistance() : help(true))}>
            <Lightbulb />
            {independent ? '申请帮助' : '我卡住了'}
          </button>
        )}
      </div>
      <div className="read-bodies">
        {showOriginal && (
          <section className="original-view" hidden={tab !== 'question'} aria-label="原站网页">
            <div className="original-bar row wrap tight">
              <strong className="mono">洛谷 · {p.id}</strong>
              <External url={original}>在原站看题</External>
              <button
                autoFocus
                onClick={() => {
                  setReadingUrl('')
                  requestAnimationFrame(() => opener.current?.focus())
                }}
              >
                <X /> 收起原题
              </button>
            </div>
            {/* Only the remote site renders the page. A cross-origin load event
                does not indicate success, so keep the direct link available. */}
            <iframe
              title={'洛谷原题 ' + p.id}
              sandbox="allow-scripts allow-same-origin"
              {...{ credentialless: true }}
              allow="clipboard-read 'none'; clipboard-write 'none'; fullscreen 'none'"
              referrerPolicy="no-referrer"
              src={original}
            />
          </section>
        )}
        <div
          className="read-scroll"
          hidden={tab !== 'question' || !!showOriginal}
          ref={section}
          onMouseUp={() => select(window.getSelection()?.toString().trim().slice(0, 3000) || '')}
        >
          <div className="statement stack">
            <div className="row wrap tight">
              <Badge tone={local ? 'ok' : 'info'}>{platform[p.platform] || p.platform}</Badge>
              {p.quiz && !contest && (
                <small className="muted">推演题 · 约 {p.minutes} 分钟 · 选出答案就好，不用写代码</small>
              )}
              {original && p.id !== p.title && <small className="muted mono">{p.id}</small>}
              {independent && <Badge tone="warn">独立检测</Badge>}
              {contest && <Badge tone="warn">限时训练</Badge>}
              {allowed && !local && p.platform !== 'lab' && (!original || !!p.revision) && (
                <button className="text push" onClick={() => startEdit().catch(fail)}>
                  <FilePenLine />
                  {p.revision ? '编辑题面' : '导入题面'}
                </button>
              )}
            </div>
            <h1>{p.title}</h1>
            {original && (
              <div className="original-actions stack">
                <div className="row wrap">
                  {canEmbed && (
                    <button className="primary" ref={opener} onClick={() => setReadingUrl(original)}>
                      <Globe /> 显示原题
                    </button>
                  )}
                  <External url={original} primary={!canEmbed}>
                    在原站看题
                  </External>
                </div>
                <p className="muted">
                  {canEmbed ? (
                    '点击后在这里显示洛谷网页。若页面空白，或需登录、提交，请在原站操作。'
                  ) : (
                    <>
                      原题将在新标签页打开。
                      <span className="split-tip">浏览器支持分屏时，可右键上方链接，选择分屏打开。</span>
                    </>
                  )}
                </p>
                {!p.revision && allowed && (
                  <p className="muted">本站不读取原站题面。要自测时，可把样例粘贴到「自定义输入」。</p>
                )}
              </div>
            )}
            {selection && allowed && (
              <button className="link selection-ask" onClick={() => request({ selection })}>
                <Bot />
                问老师选中内容
              </button>
            )}
            {p.statement && <Markdown text={p.statement} />}
            {original && !p.revision && allowed && (
              <button className="text original-import" onClick={() => startEdit().catch(fail)}>
                <FilePenLine /> 粘贴题面或导入文件
              </button>
            )}
            {!p.statement && !original && (
              <Empty>
                {contest
                  ? '本场未提供站内题面，请按比赛规则读题。'
                  : '直接写代码，或添加自己的题目描述与样例。'}
                {allowed && <button onClick={() => startEdit().catch(fail)}>粘贴题面或导入文件</button>}
              </Empty>
            )}
            {(
              [
                ['输入格式', p.input],
                ['输出格式', p.output],
                ['数据范围', p.constraints],
              ] as const
            ).map(([label, text]) =>
              text ? (
                <section key={label}>
                  <h3>{label}</h3>
                  <Markdown text={text} />
                </section>
              ) : null,
            )}
            {p.quiz && !contest && (
              <CheckQuestion
                quiz={p.quiz}
                id={p.id}
                kind="problem"
                initial={c.data.quizResponse}
                attempt={s.attempt}
                independent={independent}
                finish={complete}
                onAnswer={(answer) => onQuiz(answer.correct)}
              />
            )}
            <Samples list={p.samples} add={cases} />
            {allowed && (
              <>
                {p.skills?.length > 0 && (
                  <details>
                    <summary>展开知识点</summary>
                    <div className="row wrap">
                      {p.skills.map((k) => (
                        <button key={k} onClick={() => see(k)}>
                          {lessonName(catalog, k)}
                        </button>
                      ))}
                    </div>
                  </details>
                )}
                {local && (
                  <details>
                    <summary>逐级提示与解析</summary>
                    <div className="stack">
                      <p className="muted small">查看提示会记录实际帮助程度。先独立完成，再展开核对。</p>
                      {hints.map((h, i) => (
                        <div key={i} className="predict">
                          <Markdown text={h} />
                        </div>
                      ))}
                      {hints.length < 3 && (
                        <button onClick={() => hint().catch(fail)}>
                          提示 {hints.length + 1} · {['先观察什么', '关键性质', '伪代码'][hints.length]}
                        </button>
                      )}
                      <SolutionView refId={p.id} paper={!!p.quiz} />
                    </div>
                  </details>
                )}
              </>
            )}
            {!contest && !p.quiz && (
              <button onClick={complete}>{independent ? '交卷与复盘' : '记录思路与复盘'}</button>
            )}
          </div>
        </div>
        {tab === 'course' && allowed && (
          <div className="read-scroll">
            <CoursePane
              id={courseId}
              see={(id) =>
                flushLessons(lessonSaves)
                  .then(() => see(id))
                  .catch(fail)
              }
              close={() => changeTab('question')}
              openAfterSave={openAfterSave}
            />
          </div>
        )}
        {tab === 'notes' && allowed && (
          <div className="read-scroll">
            <Notes problem={p} snapshot={s.id} />
          </div>
        )}
      </div>
      {ask && allowed && (
        <>
          {aiMode === 'bottom' && (
            <Divider
              axis="y"
              container={split}
              value={height}
              low={22}
              high={85}
              reset={53}
              reversed
              onChange={resize}
              onSave={(teacher) => preferences({ prefs: { teacher } }).catch(fail)}
              label="调整老师面板高度"
            />
          )}
          <div className="teaching-area" style={{ height: aiMode === 'bottom' ? height + '%' : undefined }}>
            <div className="row tight ai-controls">
              <small>AI 老师</small>
              <button
                className="icon ghost push"
                aria-label="展开至全栏"
                onClick={() => display(aiMode === 'full' ? 'bottom' : 'full')}
              >
                {aiMode === 'full' ? <Minimize2 /> : <Maximize2 />}
              </button>
              <button
                className="icon ghost"
                aria-label="弹出侧栏"
                onClick={() => display(aiMode === 'side' ? 'bottom' : 'side')}
              >
                <PanelRightOpen />
              </button>
              <button className="icon ghost" aria-label="收起老师" onClick={closeAsk}>
                <X />
              </button>
            </div>
            <div className="teacher-body">
              <Teacher
                scope="problem"
                subject={p.id}
                title={p.title}
                selection={ask.selection}
                materials={parts}
                snapshotId={s.id}
                dirty={c.sync !== 'synced'}
                onProblem={openAfterSave}
                onLesson={see}
                onJump={jump}
                onCaseJump={(label) => {
                  run.current?.jumpCase(label)
                  expand()
                }}
                onReview={complete}
                onCase={(input, expected) => cases([{ name: '老师建议', input, expected }])}
                onDraftFile={(path, content) => show({ type: 'new', path, content })}
                onPatched={(id) =>
                  api<import('../types').Snapshot>('/snapshots/' + id)
                    .then(async (snap) => {
                      if (!c.isCurrent(s.id) || c.live.current.files !== s.files) {
                        flash('草稿已更新，请打开版本历史比较。', 'info')
                        return
                      }
                      if (snap.workspace === s.workspace) c.replace({ ...c.data, snapshot: snap })
                      else openAfterSave('w' + snap.workspace)
                    })
                    .catch(fail)
                }
              />
            </div>
          </div>
        </>
      )}
      {stuck && <Stuck c={c} see={see} close={() => help(false)} />}
      {form && (
        <StatementEditor
          id={p.id}
          close={() => setForm(false)}
          saved={() => {
            setForm(false)
            c.activate({ workspace: s.workspace }, false).catch(fail)
          }}
        />
      )}
    </div>
  )
}
