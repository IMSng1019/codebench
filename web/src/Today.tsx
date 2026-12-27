import { useState } from 'react'
import {
  ArrowRight,
  ArrowUpRight,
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
import { launch, newDraft, plan, resolveTitle, useSite } from './site'
import type { Dashboard, Task } from './types'
import './today.css'

function Journey({ task }: { task: Task }) {
  const { catalog, dashboard } = useSite()
  const d = dashboard!
  const course = catalog.lessons.find((item) => item.id === task.skill)
  if (task.kind !== 'lesson' || !course) return null
  const progress = d.skills[course.id]
  return (
    <div className="journey">
      <div className="between">
        <h3>这次怎么练</h3>
        <small className="muted">按你的进度，随时可以停下</small>
      </div>
      <div className="journey-steps">
        {[
          {
            icon: BookMarked,
            label: '理解原理',
            hint: '推导与手算',
            action: () => study(course.id),
            done: progress.checked,
          },
          {
            icon: CodeXml,
            label: '动手实现',
            hint: '引导练习',
            action: () => work(course.guided),
            done: d.records.some((r) => r.ref === course.guided && r.verified),
          },
          {
            icon: Waypoints,
            label: '独立迁移',
            hint: '陌生变式',
            action: () => go('map', course.id),
            done: progress.transfer,
          },
        ].map(({ label, hint, icon: Icon, done, action }, i) => (
          <button key={label} onClick={action} className={'journey-step ' + (done ? 'done' : '')}>
            <span className="journey-icon">{done ? <Check /> : <Icon />}</span>
            <span>
              <strong>{label}</strong>
              <small>{done ? '已完成' : hint}</small>
            </span>
            <i>0{i + 1}</i>
          </button>
        ))}
      </div>
    </div>
  )
}

export function Today() {
  const { user, dashboard, catalog, preferences, reload } = useSite()
  const [skip, setSkip] = useState<string[]>([])
  const [custom, toggle] = useState(false)
  const [detail, setDetail] = useState(false)
  const alt = useData<Dashboard>(
    skip.length
      ? '/dashboard?compact=1&minutes=' +
          user.minutes +
          skip.map((r) => '&skip=' + encodeURIComponent(r)).join('')
      : null,
  )
  const d = dashboard!
  const tasks = alt.data?.tasks || d.tasks
  const task = tasks[0]
  const pinned = d.plan.some((p) => p.ref === task?.ref && p.pinned)
  const duration = (minutes: number) =>
    preferences({ minutes })
      .then(() => {
        setSkip([])
        toggle(false)
        reload()
      })
      .catch(fail)
  const continueLast = () => {
    if (d.lastKind === 'lesson') return study(d.lastRef)
    const draft = d.drafts.find((t) => t.problemId === d.lastRef)
    if (draft) return go('work', 'w' + draft.workspace)
    work(d.lastRef)
  }
  const counts = d.goalIds.map((k) => d.skills[k])
  const mastered = counts.filter((k) => k.status === '已掌握').length
  const ready = d.reviews.filter((t) => t.ready)
  const date = new Date(d.today + 'T12:00:00')
  const primaryLabel = task
    ? {
        review: '开始复习',
        resume: '继续练习',
        lesson: '开始学习',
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
            <strong>{d.verifiedGoal ? '阶段目标已达成' : '目标下的技能均已标为掌握'}</strong>
            <p className="muted">查看证据、复习安排与下一阶段选择。</p>
          </div>
          <button className="primary" onClick={() => go('map')}>
            阶段回顾
            <ArrowRight />
          </button>
        </div>
      )}
      <div className="today-grid">
        <div className="today-left">
          {task ? (
            <div className="card current-card">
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
                    <button onClick={next}>
                      {primaryLabel}
                      <ArrowRight />
                    </button>
                    <button className="next-alt" onClick={() => setSkip([...skip, task.ref])}>
                      <Shuffle />
                      换一项
                    </button>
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
                {skip.length ? '本次没有更多候选' : '当前目标已没有新的必修任务。可回顾证据或选择新目标。'}
                <button onClick={() => (skip.length ? setSkip([]) : go('map'))}>
                  {skip.length ? '重新选择' : '学习地图'}
                </button>
              </Empty>
            </div>
          )}
          <section className="card draft-section">
            <div className="section-head">
              <h2>最近的草稿</h2>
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
                  <small>
                    {item.language === 'python3'
                      ? 'Python 3'
                      : item.language === 'cpp17'
                        ? 'GNU++17'
                        : 'GNU++20'}
                  </small>
                  <small>{dateTime(item.updated)}</small>
                  <ChevronRight />
                </button>
              ))
            ) : (
              <div className="empty-draft row">
                <span className="tile-symbol">
                  <FileCode2 />
                </span>
                <p>写下第一行代码后，可以在这里继续练习。</p>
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
              <span className="muted">已掌握的技能</span>
              <strong>
                {mastered} <span className="muted">/ {counts.length}</span>
              </strong>
            </div>
            <progress value={mastered} max={counts.length || 1} />
            <div className="row goal-stats">
              {['待诊断', '还需练习', '已能独立做'].map((label) => (
                <div key={label}>
                  <strong>{counts.filter((k) => k.gap === label).length}</strong>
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
                  继续上次<small>{resolveTitle(d.lastRef, catalog, d)}</small>
                </span>
                <ChevronRight />
              </button>
            )}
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
            <button onClick={() => go('bank')}>
              <span className="tile-symbol blue">
                <Layers3 />
              </span>
              <span className="grow">
                从题号开始<small>站内练习、原题链接或导入</small>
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
        <Modal title="本次建议的依据" onClose={() => setDetail(false)}>
          <div className="stack">
            <h3>{task.title}</h3>
            <p>{task.reason}</p>
            {task.change && <p>{task.change}</p>}
            <p className="muted">{task.condition}</p>
            {task.evidence && (
              <button onClick={() => go('review', task.evidence!)}>
                查看第 {task.evidence} 次尝试与纠正依据
              </button>
            )}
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
            <button onClick={() => go('map', task.skill)}>查看证据或调整掌握情况</button>
          </div>
        </Modal>
      )}
    </div>
  )
}
