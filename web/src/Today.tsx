import { lazy, useState } from 'react'
import {
  ArrowRight,
  ArrowUpRight,
  Brain,
  BookMarked,
  Check,
  ChevronRight,
  Clock3,
  CodeXml,
  Compass,
  FileCode2,
  Flag,
  History,
  Layers3,
  Map as Trail,
  Pin,
  Plus,
  RotateCcw,
  Shuffle,
  Timer,
  Waypoints,
} from 'lucide-react'
import { Contours } from './Auth'
import { Badge, dateTime, Empty, fail, flash, go, Modal, study, useData, work } from './ui'
import { beginCheck, launch, newDraft, openPaperPractice, plan, resolveTitle, useSite } from './site'
import { draftKind } from './practice'
import { useCourseMarks } from './CourseMarks'
import { adjacentLessons } from './learningPath'
import type { Dashboard, Task } from './types'
import './today.css'

const AddProblem = lazy(() => import('./Bank').then((module) => ({ default: module.NewProblem })))

function Journey({ task }: { task: Task }) {
  const { catalog, dashboard } = useSite()
  const d = dashboard!
  const course = catalog.lessons.find((item) => item.id === task.skill)
  if (task.kind !== 'lesson' || task.focus || !course) return null
  const progress = d.skills[course.id]
  const fresh = course.variants.find((k) => !d.seen.includes(k))
  return (
    <div className="journey">
      <div className="between">
        <h3>从哪一步开始？</h3>
        <button className="link" onClick={() => go('courses')}>
          自己选课
          <ChevronRight />
        </button>
      </div>
      <div className="journey-steps">
        {[
          {
            icon: BookMarked,
            label: '看个例子',
            hint: '边读边算 · ' + course.minutes + ' 分钟',
            action: () => study(course.id),
            done: progress.checked,
          },
          {
            icon: CodeXml,
            label: '跟着练习',
            hint: (course.guidedKind === 'quiz' ? '推演' : '编程') + ' · ' + course.guidedMinutes + ' 分钟',
            action: () => work(course.guided),
            done: d.records.some((r) => r.ref === course.guided && r.verified),
          },
          {
            icon: Waypoints,
            label: fresh ? '独立试一题' : '回顾练习',
            hint: fresh ? '新题，先不看提示' : '看看学到了什么',
            action: () => (fresh ? beginCheck(fresh).catch(fail) : go('map', course.id)),
            done: progress.transfer,
          },
        ].map(({ label, hint, icon: Icon, done, action }, i) => (
          <button key={label} onClick={action} className={'journey-step ' + (done ? 'done' : '')}>
            <span className="journey-icon">{done ? <Check /> : <Icon />}</span>
            <span>
              <strong>{label}</strong>
              <small>{done && i !== 2 ? '已完成' : hint}</small>
            </span>
            <i>0{i + 1}</i>
          </button>
        ))}
      </div>
    </div>
  )
}

export function Today() {
  const { user, dashboard, catalog, preferences, reload, bankView } = useSite()
  const actions = useCourseMarks()
  const [skip, setSkip] = useState<string[]>([])
  const [custom, toggle] = useState(false)
  const [adding, add] = useState(false)
  const [detail, setDetail] = useState(false)
  const alt = useData<Dashboard>(
    skip.length
      ? '/dashboard?compact=1&minutes=' +
          user.minutes +
          skip.map((r) => '&skip=' + encodeURIComponent(r)).join('')
      : null,
  )
  const d = dashboard!
  const changing = skip.length > 0 && !alt.data && !alt.error
  const tasks = alt.data?.tasks || d.tasks
  const task = tasks[0]
  const lesson =
    task?.kind === 'lesson' && !task.focus ? catalog.lessons.find((l) => l.id === task.ref) : undefined
  const pinned = d.plan.some((p) => p.ref === task?.ref && p.pinned)
  const checklistItem =
    lesson ??
    (task?.kind === 'problem' && !d.plan.some((p) => p.ref === task.ref)
      ? catalog.lessons.find((l) => l.guided === task.ref && d.skills[l.id].checked)
      : undefined)
  const duration = (minutes: number) =>
    preferences({ minutes })
      .then(() => {
        setSkip([])
        toggle(false)
        reload()
      })
      .catch(fail)
  const readNext =
    d.lastKind === 'lesson' && d.skills[d.lastRef]?.lessonDone
      ? adjacentLessons(catalog.lessons, d.lastRef, (k) => d.skills[k].lessonDone).unfinished
      : undefined
  const continueLast = () => {
    if (d.lastKind === 'lesson') return study(readNext?.id || d.lastRef)
    const draft = d.drafts.find(
      (t) => t.problemId === d.lastRef && !t.contest && !t.slot.startsWith('example'),
    )
    if (draft) return go('work', 'w' + draft.workspace)
    work(d.lastRef)
  }
  const counts = d.goalIds.map((k) => d.skills[k])
  const completed = counts.filter((k) => k.lessonDone).length
  const ready = d.reviews.filter((t) => t.ready)
  const date = new Date(d.today + 'T12:00:00')
  const primaryLabel = task
    ? {
        review: '开始复习',
        resume: '继续练习',
        lesson: lesson && d.lastRef === task.ref && d.lastKind === 'lesson' ? '继续学习' : '开始学习',
        problem: '打开练习',
        check: '开始独立检测',
      }[task.kind]
    : ''
  const next = () => task && launch(task).catch(fail)
  const minutes = [15, 30, 45, 60, 90]
  return (
    <div className="today-shell">
      <div className="today-title between wrap">
        <div>
          <div className="date-line">
            {date.toLocaleDateString('zh-CN', { month: 'long', day: 'numeric', weekday: 'long' })}
          </div>
          <h1>今天想练多久？</h1>
        </div>
        <div className="row wrap">
          <div className="durations" role="group" aria-label="可用时间">
            {minutes.map((m) => (
              <button key={m} aria-pressed={user.minutes === m} onClick={() => duration(m)}>
                {m} <span>分钟</span>
              </button>
            ))}
            <button aria-pressed={!minutes.includes(user.minutes)} onClick={() => toggle(true)}>
              {minutes.includes(user.minutes) ? '自定义' : user.minutes + ' 分钟'}
            </button>
          </div>
        </div>
      </div>
      {d.goalComplete && (
        <div className="card between wrap" style={{ marginBottom: 18 }}>
          <div>
            <strong>{d.verifiedGoal ? '阶段目标已达成' : '你已经把这个阶段的知识点都标为掌握了'}</strong>
            <p className="muted">回顾做过的题，看看接下来想练什么。</p>
          </div>
          <button className="primary" onClick={() => go('map')}>
            阶段回顾
            <ArrowRight />
          </button>
        </div>
      )}
      <div className="today-grid">
        <div className="today-left">
          {actions.notice}
          {alt.error && (
            <div className="between wrap" role="alert">
              {alt.error}
              <button onClick={() => setSkip([])}>回到原推荐</button>
            </div>
          )}
          {task ? (
            <div className="card current-card" aria-busy={changing}>
              <div className="current-hero">
                <Contours compact />
                <div className="focus-copy">
                  <div className="row current-label">
                    <Compass />
                    {pinned ? '已固定任务' : '今日推荐'}
                    <span /> <Clock3 />约 {task.minutes} 分钟
                  </div>
                  <h2>{task.title}</h2>
                  <p>{task.reason}</p>
                  <div className="row wrap hero-actions">
                    <button disabled={changing} onClick={next}>
                      {primaryLabel}
                      <ArrowRight />
                    </button>
                    <button
                      className="next-alt"
                      disabled={changing}
                      onClick={() => setSkip([...skip, task.ref])}
                    >
                      <Shuffle />
                      换一项
                    </button>
                    {checklistItem && !d.skills[checklistItem.id].marked && (
                      <button
                        className="next-alt"
                        title={'将「' + checklistItem.title + '」标为已完成，不改变练习成绩'}
                        disabled={actions.pending || changing}
                        onClick={async () => {
                          if (await actions.mark([checklistItem.id], true)) setSkip([])
                        }}
                      >
                        <Check />
                        这节我会了
                      </button>
                    )}
                  </div>
                </div>
              </div>
              <div className="current-end">
                <Journey task={task} />
                <div className="between wrap current-controls">
                  <button className="text" onClick={() => setDetail(true)}>
                    为什么推荐这项 <ChevronRight />
                  </button>
                  <div className="row">
                    {skip.length > 0 && (
                      <button className="text" onClick={() => setSkip(skip.slice(0, -1))}>
                        <RotateCcw />
                        上一项
                      </button>
                    )}
                    <button
                      className="text"
                      onClick={() =>
                        plan(task.ref, task.kind, pinned ? 'unpin' : 'pin')
                          .then(() => {
                            setSkip([])
                            flash(pinned ? '已取消固定' : '已固定任务')
                          })
                          .catch(fail)
                      }
                    >
                      <Pin />
                      {pinned ? '取消固定' : '固定任务'}
                    </button>
                    <button
                      className="text"
                      onClick={() =>
                        plan(task.ref, task.kind, 'defer')
                          .then(() => {
                            setSkip([])
                            flash('已推迟到明天')
                          })
                          .catch(fail)
                      }
                    >
                      <Timer />
                      稍后再学
                    </button>
                  </div>
                </div>
              </div>
            </div>
          ) : (
            <div className="card">
              <Empty>
                {skip.length
                  ? '这次的推荐都看过了。'
                  : !counts.length
                    ? '这个方向的课程还在准备中。先从现有课程里挑一节吧。'
                    : completed === counts.length
                      ? '这个目标里的课程都完成了。想检验一下，可以挑一道没见过的题。'
                      : '今天暂时没有新的安排。想继续的话，可以自己选一节课。'}
                <div className="row wrap">
                  <button onClick={() => (skip.length ? setSkip([]) : go('courses'))}>
                    {skip.length ? '重新选择' : '查看课程'}
                  </button>
                  <button className="primary" onClick={() => go('bank')}>
                    去题库练习
                    <ArrowRight />
                  </button>
                </div>
              </Empty>
            </div>
          )}
          <section className="card draft-section">
            <div className="section-head">
              <h2>最近的练习</h2>
              <button className="link" onClick={() => go('work')}>
                工作台 <ArrowUpRight />
              </button>
            </div>
            {d.drafts.length ? (
              d.drafts.slice(0, 3).map((item) => (
                <button
                  key={item.workspace}
                  onClick={() => go('work', 'w' + item.workspace)}
                  className="draft-item"
                >
                  <span className="tile-symbol">
                    <FileCode2 />
                  </span>
                  <span className="grow truncate">{item.title}</span>
                  <Badge tone={item.slot.startsWith('example') ? 'warn' : ''}>{draftKind(item)}</Badge>
                  {item.kind !== 'quiz' && (
                    <small>
                      {item.language === 'python3'
                        ? 'Python 3'
                        : item.language === 'cpp17'
                          ? 'GNU++17'
                          : 'GNU++20'}
                    </small>
                  )}
                  <small className="draft-date">{dateTime(item.updated)}</small>
                  <ChevronRight />
                </button>
              ))
            ) : (
              <div className="empty-draft row">
                <span className="tile-symbol">
                  <FileCode2 />
                </span>
                <p>打开过的题和草稿都会留在这里。</p>
                <button className="push" onClick={() => newDraft().catch(fail)}>
                  <Plus />
                  新建草稿
                </button>
              </div>
            )}
          </section>
        </div>
        <aside className="today-aside">
          <section className="card target-card">
            <div className="section-head">
              <h2>学习目标</h2>
              <button className="text" onClick={() => go('settings')}>
                调整
              </button>
            </div>
            <div className="goal-label row">
              <span className="tile-symbol">
                <Flag />
              </span>
              <strong>{catalog.goals[user.goal]}</strong>
            </div>
            <div className="between small">
              <span className="muted">{counts.length ? '已完成课程' : '课程准备中'}</span>
              <strong>
                {counts.length > 0 && (
                  <>
                    {completed} <span className="muted">/ {counts.length}</span>
                  </>
                )}
              </strong>
            </div>
            {counts.length > 0 && (
              <progress value={completed} max={counts.length} aria-label="目标课程完成进度" />
            )}
            <div className="row goal-stats">
              {[
                ['手动完成', counts.filter((k) => k.marked).length],
                ['小测通过', counts.filter((k) => k.checked).length],
                ['独立掌握', counts.filter((k) => k.mastered).length],
              ].map(([label, total]) => (
                <div key={label}>
                  <strong>{total}</strong>
                  <small>{label}</small>
                </div>
              ))}
            </div>
            <button className="full" onClick={() => go('map')}>
              <Trail /> 查看学习地图
              <ChevronRight className="push" />
            </button>
          </section>
          <section className="card shortcut-card">
            <h2>快速开始</h2>
            {d.lastRef && (
              <button onClick={continueLast}>
                <span className="tile-symbol">
                  <History />
                </span>
                <span className="grow">
                  {readNext ? '接着往下学' : '继续上次'}
                  <small>{readNext?.title || resolveTitle(d.lastRef, catalog, d)}</small>
                </span>
                <ChevronRight />
              </button>
            )}
            <button onClick={() => openPaperPractice(bankView)}>
              <span className="tile-symbol">
                <Brain />
              </span>
              <span className="grow">
                推演热身<small>用纸笔想一想，不用写代码</small>
              </span>
              <ChevronRight />
            </button>
            <button onClick={() => go('review')}>
              <span className="tile-symbol amber">
                <RotateCcw />
              </span>
              <span className="grow">
                间隔复习
                <small>{ready.length ? '有 ' + ready.length + ' 道题到期' : '今天没有到期的复习'}</small>
              </span>
              <ChevronRight />
            </button>
            <button onClick={() => add(true)}>
              <span className="tile-symbol blue">
                <Layers3 />
              </span>
              <span className="grow">
                从题号开始<small>输入题号、粘贴链接或导入题面</small>
              </span>
              <ChevronRight />
            </button>
            <button onClick={() => go('contest')}>
              <span className="tile-symbol">
                <Timer />
              </span>
              <span className="grow">
                限时模拟<small>自己组题，练习机时分配</small>
              </span>
              <ChevronRight />
            </button>
          </section>
        </aside>
      </div>
      {adding && <AddProblem close={() => add(false)} />}
      {custom && (
        <Modal title="自定义练习时间" onClose={() => toggle(false)}>
          <form
            className="stack"
            onSubmit={(e) => {
              e.preventDefault()
              duration(Number(new FormData(e.currentTarget).get('minutes')))
            }}
          >
            <label>
              空闲时间（分钟）
              <input
                autoFocus
                name="minutes"
                type="number"
                min={1}
                max={720}
                defaultValue={user.minutes}
                required
              />
            </label>
            <button className="primary">重新安排</button>
          </form>
        </Modal>
      )}
      {detail && task && (
        <Modal title="为什么推荐这项" onClose={() => setDetail(false)}>
          <div className="stack">
            <h3>{task.title}</h3>
            {lesson ? (
              <div className="stack tight">
                <p>
                  这次你有 {user.minutes} 分钟。
                  {lesson.minutes + lesson.guidedMinutes <= user.minutes
                    ? '可以先看例子，再用一道题试试。'
                    : lesson.minutes <= user.minutes
                      ? '先看例子就够了，练习可以下次再做。'
                      : '先做开头的手算，想到哪里就记到哪里。'}
                </p>
                <div className="time-plan stack tight">
                  <div className="between">
                    <span>讲解和手算</span>
                    <strong>{lesson.minutes} 分钟</strong>
                  </div>
                  <div className="between">
                    <span>{d.problemNames[lesson.guided]}</span>
                    <strong>{lesson.guidedMinutes} 分钟</strong>
                  </div>
                  {user.minutes >= lesson.minutes + lesson.guidedMinutes + 5 && (
                    <div className="between">
                      <span>回顾思路</span>
                      <strong>5 分钟</strong>
                    </div>
                  )}
                </div>
                <p>{task.reason}</p>
              </div>
            ) : (
              <p>{task.reason}</p>
            )}
            {task.change && <p>{task.change}</p>}
            <p className="muted">{task.condition}</p>
            {task.evidence && <button onClick={() => go('review', task.evidence!)}>回顾这次练习</button>}
            {tasks.length > 1 && <h3>其他选择</h3>}
            {tasks.slice(1).map((t) => (
              <div className="between" key={t.ref}>
                <div>
                  <strong>{t.title}</strong> <Badge>{t.minutes} 分钟</Badge>
                  <p className="small muted">{t.reason}</p>
                </div>
                <button onClick={() => launch(t).catch(fail)}>开始</button>
              </div>
            ))}
            <button onClick={() => go('map', task.skill)}>查看学习记录或修改自评</button>
          </div>
        </Modal>
      )}
    </div>
  )
}
