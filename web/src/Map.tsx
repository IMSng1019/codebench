import { useEffect, useMemo, useRef, useState, type PointerEvent } from 'react'
import {
  ArrowRight,
  Award,
  BookOpen,
  Bot,
  Brain,
  CheckCircle2,
  ChevronRight,
  CircleDashed,
  CircleDot,
  Focus,
  GitBranch,
  List,
  Medal,
  Minus,
  Plus,
  RotateCcw,
  Shuffle,
  Star,
  Target,
  Trophy,
} from 'lucide-react'
import { post } from './api'
import { Badge, dateTime, Empty, fail, flash, go, Heading, Modal, Query, study, work } from './ui'
import { beginCheck, lessonName, useSite } from './site'
import type { Skill } from './types'
import { Teacher } from './tutor'
import { GoalReport } from './GoalReport'
import { CourseSummary, MarkButton, useCourseMarks } from './CourseMarks'
import './map.css'

export function statusTone(status: string) {
  return status === '已掌握' ? 'ok' : status === '待复习' ? 'warn' : status === '未学' ? '' : 'info'
}
export function StatusDot({ status }: { status: string }) {
  const Icon =
    status === '已掌握'
      ? CheckCircle2
      : status === '待复习'
        ? RotateCcw
        : status === '未学'
          ? CircleDashed
          : CircleDot
  return <Icon />
}
export type LayoutPoint = { x: number; y: number }
export function layout(items: Skill[], focus: string, compact: boolean) {
  const target = items.find((t) => t.id === focus)
  const columns = new Map<number, Skill[]>()
  const positions = new Map<string, LayoutPoint>()
  const layers = new Map<string, number>()
  const lookup = new Map(items.map((t) => [t.id, t]))
  function layer(t: Skill): number {
    if (layers.has(t.id)) return layers.get(t.id)!
    const parents = t.prerequisites.map((k) => lookup.get(k)).filter((s): s is Skill => !!s)
    const level = parents.length ? Math.max(...parents.map(layer)) + 1 : 0
    layers.set(t.id, level)
    return level
  }
  for (const item of items) {
    const level = compact
      ? item.id === focus
        ? 1
        : target?.prerequisites.includes(item.id)
          ? 0
          : 2
      : layer(item)
    const column = columns.get(level) || []
    column.push(item)
    columns.set(level, column)
  }
  const rowGap = 96,
    colGap = compact ? 238 : 255
  const height = Math.max(400, Math.max(1, ...[...columns.values()].map((c) => c.length)) * rowGap + 72)
  for (const [key, list] of columns) {
    list.forEach((item, index) =>
      positions.set(item.id, {
        x: 36 + colGap * key,
        y: height / 2 + rowGap * (index - (list.length - 1) / 2) - 33,
      }),
    )
  }
  return { positions, height, width: Math.max(...columns.keys(), compact ? 2 : 1) * colGap + 261 }
}

function Graph({
  selected,
  choose,
  items,
  compact,
  description,
}: {
  selected: string
  choose: (id: string) => void
  items: Skill[]
  compact: boolean
  description: (message: string) => void
}) {
  const { dashboard, catalog } = useSite()
  const { positions, width, height } = useMemo(
    () => layout(items, selected, compact),
    [items, selected, compact],
  )
  const [zoom, scale] = useState(1)
  const [narrow, resize] = useState(() => matchMedia('(max-width:680px)').matches)
  useEffect(() => {
    const media = matchMedia('(max-width:680px)')
    const update = () => resize(media.matches)
    media.addEventListener('change', update)
    return () => media.removeEventListener('change', update)
  }, [])
  const viewport = useRef<HTMLDivElement>(null)
  const drag = useRef<{ x: number; y: number; left: number; top: number } | null>(null)
  function center() {
    const el = viewport.current,
      point = positions.get(selected)
    if (!el || !point) return
    el.scrollTo({
      left: (point.x + 91) * zoom - el.clientWidth / 2,
      top: (point.y + 33) * zoom - el.clientHeight / 2,
    })
  }
  useEffect(() => {
    center()
    window.addEventListener('resize', center)
    return () => window.removeEventListener('resize', center)
  }, [selected, compact, zoom, width, height, narrow])
  function start(e: PointerEvent<HTMLDivElement>) {
    if ((e.target as HTMLElement).closest('button,[role=button]')) return
    drag.current = {
      x: e.clientX,
      y: e.clientY,
      left: e.currentTarget.scrollLeft,
      top: e.currentTarget.scrollTop,
    }
    e.currentTarget.setPointerCapture(e.pointerId)
  }
  function move(e: PointerEvent<HTMLDivElement>) {
    const state = drag.current
    if (!state) return
    e.currentTarget.scrollTo(state.left + state.x - e.clientX, state.top + state.y - e.clientY)
  }
  if (narrow && compact) {
    const current = items.find((n) => n.id === selected)!
    const state = dashboard!.skills[selected]
    const parents = items.filter((n) => current.prerequisites.includes(n.id))
    const onward = items.filter((n) => n !== current && !parents.includes(n))
    const group = (title: string, entries: Skill[]) =>
      entries.length > 0 && (
        <div className="stack tight">
          <small className="muted">{title}</small>
          <div className="row wrap tight">
            {entries.map((l) => (
              <button key={l.id} className="small" onClick={() => choose(l.id)}>
                {dashboard!.skills[l.id].lessonDone && <CheckCircle2 />}
                {l.title}
              </button>
            ))}
          </div>
        </div>
      )
    return (
      <div className="map-route stack">
        {group('需要时回顾', parents)}
        <button
          className="map-node chosen"
          aria-current="step"
          onClick={() => document.getElementById('skill-detail')?.scrollIntoView({ block: 'start' })}
        >
          <span className="node-check">
            <StatusDot status={state.lessonDone ? '已掌握' : state.status} />
          </span>
          <span className="grow">
            <strong>{current.title}</strong>
            <small>
              {state.due ? '该复习了' : state.lessonDone ? '课程已完成' : state.status} · 查看学习记录
            </small>
          </span>
          <ChevronRight />
        </button>
        {group('接着学', onward)}
      </div>
    )
  }
  return (
    <div className="map-surface">
      <div
        className="viewport"
        ref={viewport}
        onPointerDown={start}
        onPointerMove={move}
        onPointerUp={() => (drag.current = null)}
        onPointerCancel={() => (drag.current = null)}
      >
        <div
          style={{
            width: width * zoom,
            height: height * zoom,
            margin: 'auto',
            overflow: 'hidden',
            flexShrink: 0,
          }}
        >
          <div className="map-canvas" style={{ width, height, transform: 'scale(' + zoom + ')' }}>
            <svg width={width} height={height}>
              {items.flatMap((child) =>
                (compact
                  ? positions.get(child.id)!.x > positions.get(selected)!.x
                    ? [selected]
                    : child.id === selected
                      ? child.prerequisites
                      : []
                  : child.prerequisites
                ).map((id) => {
                  const p = positions.get(id),
                    q = positions.get(child.id)!
                  if (!p) return null
                  const path =
                    'M ' +
                    (p.x + 182) +
                    ' ' +
                    (p.y + 33) +
                    ' C ' +
                    (p.x + 226) +
                    ' ' +
                    (p.y + 33) +
                    ', ' +
                    (q.x - 44) +
                    ' ' +
                    (q.y + 33) +
                    ', ' +
                    q.x +
                    ' ' +
                    (q.y + 33)
                  const suggested = !child.prerequisites.includes(id)
                  const reason = suggested
                    ? '这是一条建议路线。' +
                      (dashboard!.tasks.find((t) => t.skill === child.id)?.reason ||
                        '这两节课在同一章，可以放在一起学。')
                    : lessonName(catalog, id) +
                      ' 是「' +
                      child.title +
                      '」里会用到的知识。已经会了就可以直接往后学。'
                  return (
                    <g
                      key={child.id + id}
                      role="button"
                      aria-label={reason}
                      tabIndex={0}
                      onClick={() => description(reason)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault()
                          description(reason)
                        }
                      }}
                      className={'wire ' + (id === selected || child.id === selected ? 'chosen' : '')}
                    >
                      <title>{reason}</title>
                      <path d={path} stroke="transparent" strokeWidth="18" fill="none" />
                      <path
                        d={path}
                        className="wire-visible"
                        strokeDasharray={suggested ? '5 4' : undefined}
                      />
                      <circle cx={q.x - 3} cy={q.y + 33} r="3" />
                    </g>
                  )
                }),
              )}
            </svg>
            {items.map((node) => {
              const p = positions.get(node.id)!,
                state = dashboard!.skills[node.id]
              return (
                <button
                  key={node.id}
                  aria-current={selected === node.id ? 'step' : undefined}
                  className={
                    'map-node ' +
                    (state.lessonDone ? 'ok' : statusTone(state.status)) +
                    (selected === node.id ? ' chosen' : '')
                  }
                  style={{ top: p.y, left: p.x }}
                  onClick={() => choose(node.id)}
                >
                  <span className="node-check">
                    {state.lessonDone ? <CheckCircle2 /> : <StatusDot status={state.status} />}
                  </span>
                  <span>
                    <strong>{node.title}</strong>
                    <small>
                      {state.due
                        ? '该复习了'
                        : state.marked
                          ? '课程已完成'
                          : state.lessonDone && state.checked && state.status === '学习中'
                            ? '小测已通过'
                            : state.status}
                      {state.marked
                        ? ' · 手动'
                        : state.manual
                          ? ' · 自评'
                          : state.assisted && !state.independent
                            ? ' · 有提示'
                            : ''}
                    </small>
                  </span>
                </button>
              )
            })}
          </div>
        </div>
      </div>
      {compact && (
        <div className="map-key">
          <span>先修</span>
          <span>当前技能</span>
          <span>建议去向</span>
        </div>
      )}
      <div className="scale-control row">
        <button aria-label="缩小" onClick={() => scale(Math.max(0.45, zoom - 0.1))}>
          <Minus />
        </button>
        {Math.round(zoom * 100)}%
        <button aria-label="放大" onClick={() => scale(Math.min(1.8, zoom + 0.1))}>
          <Plus />
        </button>
        <button aria-label="定位所选节点" onClick={center}>
          <Focus />
        </button>
      </div>
    </div>
  )
}

function InspectSkill({ item, choose }: { item: Skill; choose: (k: string) => void }) {
  const { catalog, dashboard, reload, preferences, user } = useSite()
  const actions = useCourseMarks()
  const d = dashboard!,
    state = d.skills[item.id]
  const next = item.variants.find((k) => !d.seen.includes(k))
  async function adjust(status: string) {
    await post('/assess', { ref: item.id, status })
    flash('自评已更新，做过的题和成绩都保留了')
    reload()
  }
  return (
    <aside id="skill-detail" className="card skill-inspect stack">
      <div className="between">
        <Badge tone={statusTone(state.status)}>
          {state.marked && !state.manual && ['未学', '学习中'].includes(state.status)
            ? '课程已完成'
            : state.status}
          {state.manual ? ' · 自评' : ''}
        </Badge>
        <button
          className="text"
          onClick={() =>
            preferences({ focus: user.focus === item.id ? '' : item.id })
              .then(reload)
              .catch(fail)
          }
        >
          <Target />
          {user.focus === item.id ? '取消专题' : '设为专题'}
        </button>
      </div>
      <div>
        <h2>{item.title}</h2>
        <p className="muted">{item.intro}</p>
      </div>
      <div className="row tight wrap">
        {item.prerequisites.map((id) => (
          <button className="small" key={id} onClick={() => choose(id)}>
            <StatusDot status={d.skills[id].status} />
            {lessonName(catalog, id)}
          </button>
        ))}
        {!item.prerequisites.length && <small className="muted">可以从这里开始</small>}
      </div>
      <div className="stack tight">
        <div className="row tight wrap">
          <button className="primary grow" onClick={() => study(item.id)}>
            <BookOpen />
            打开课程
          </button>
          <MarkButton id={item.id} progress={state} actions={actions} />
        </div>
        <div className="row tight">
          <button className="grow" onClick={() => work(item.guided)}>
            引导练习
          </button>
          <button className="grow" disabled={!next} onClick={() => next && beginCheck(next).catch(fail)}>
            独立检测
          </button>
        </div>
        {!next && <small className="muted">本专题的陌生变式已用完。可以复习或选择其他专题。</small>}
      </div>
      <CourseSummary progress={state} />
      <div className="evidence-list divide stack tight">
        <strong>我的练习记录</strong>
        {Object.entries(catalog.dimensions).map(([id, label]) => (
          <div className="between" key={id}>
            <span className="muted">{label}</span>
            <span>{state.dimensions[id] ? state.dimensions[id] + ' 次独立完成' : '暂无记录'}</span>
          </div>
        ))}
        <div className="row wrap tight">
          {state.evidence.slice(-4).map((pk) => (
            <button className="link" key={pk} onClick={() => go('review', pk)}>
              {d.problemNames[d.records.find((r) => r.id === pk)?.ref || ''] || '练习 #' + pk}
            </button>
          ))}
        </div>
        <p className="muted">
          {state.independent < 2
            ? state.independent
              ? '再独立做一道不同的题，看看能不能自己找出方法。'
              : '想检验一下？试着独立做两道不同的题。课程进度可以单独标记。'
            : !state.explain
              ? '补充对关键条件的解释。'
              : !state.transfer
                ? '试一次陌生变式。'
                : !state.delayed
                  ? '隔天再试一次，不看旧代码，看看还记不记得。'
                  : '你已独立做过不同的题，隔天也能想起来。'}
        </p>
        <label>
          我觉得自己学到哪了
          <select
            aria-label="调整掌握判断"
            value={state.manual ? state.status : 'auto'}
            onChange={(e) => adjust(e.target.value).catch(fail)}
          >
            <option value="auto">依据学习记录</option>
            {catalog.states.map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </label>
      </div>
    </aside>
  )
}

export function SkillMap({ initial }: { initial?: string }) {
  const { dashboard, catalog, user } = useSite()
  const d = dashboard!,
    lessons = catalog.lessons
  const start =
    initial && d.skills[initial]
      ? initial
      : user.focus || d.tasks.find((t) => d.skills[t.skill])?.skill || 'prefix'
  const [selected, select] = useState(start)
  const [mode, change] = useState<'personal' | 'all' | 'list'>('personal')
  const [query, search] = useState('')
  const [reason, explain] = useState('')
  const [asking, ask] = useState(false)
  const active = lessons.find((item) => item.id === selected) || lessons[0]
  const results = lessons.filter((n) =>
    [
      n.title,
      n.intro,
      n.chapter,
      n.id,
      n.guided,
      d.problemNames[n.guided],
      ...n.variants,
      ...n.variants.map((k) => d.problemNames[k]),
      ...n.keywords,
    ]
      .join(' ')
      .toLowerCase()
      .includes(query.toLowerCase().trim()),
  )
  const children = lessons.filter((s) => s.prerequisites.includes(active.id))
  const proposed = d.tasks.map((t) => lessons.find((l) => l.id === t.skill)).filter((l): l is Skill => !!l)
  const compare = (a: Skill, b: Skill) => Number(d.skills[b.id].due) - Number(d.skills[a.id].due)
  const sameChapter = lessons.filter((l) => l.chapter === active.chapter)
  const choices = [...children.sort(compare), ...proposed, ...sameChapter].filter(
    (l) => !d.skills[l.id].lessonDone || d.skills[l.id].due,
  )
  const next = Array.from(
    new Set(choices.filter((l) => l.id !== active.id && !active.prerequisites.includes(l.id))),
  ).slice(0, Math.min(4, Math.max(2, children.length)))
  const show =
    mode === 'personal'
      ? [...active.prerequisites.map((id) => lessons.find((s) => s.id === id)!), active, ...next]
      : lessons
  const choose = (id: string) => {
    select(id)
    search('')
    explain('')
  }
  return (
    <>
      <Heading
        title="学习地图"
        sub={
          !d.goalIds.length
            ? catalog.goals[user.goal] + ' · 课程准备中'
            : catalog.goals[user.goal] +
              ' · ' +
              d.goalIds.filter((k) => d.skills[k].lessonDone).length +
              ' / ' +
              d.goalIds.length +
              ' 节课已完成'
        }
      >
        <button onClick={() => ask(true)}>
          <Bot />问 AI 老师
        </button>
        <button className="primary" onClick={() => go('growth')}>
          <Trophy />
          我的成长 <ChevronRight />
        </button>
      </Heading>
      <div className="map-layout">
        <section className="card map-card">
          <div className="between wrap map-top">
            <div className="segments">
              <button
                className={mode === 'personal' ? 'active' : ''}
                onClick={() => {
                  change('personal')
                  choose(start)
                }}
              >
                <GitBranch />
                我的下一步
              </button>
              <button className={mode === 'all' ? 'active' : ''} onClick={() => change('all')}>
                全部知识
              </button>
              <button className={mode === 'list' ? 'active' : ''} onClick={() => change('list')}>
                <List />
                按章节
              </button>
            </div>
            <div className="map-search">
              <Query placeholder="搜索技能或题目编号" value={query} onChange={search} />
              {query && (
                <div className="pop">
                  {results.slice(0, 12).map((t) => (
                    <button
                      key={t.id}
                      onClick={() => {
                        choose(t.id)
                        change('personal')
                      }}
                    >
                      {t.title}
                    </button>
                  ))}
                  {!results.length && <Empty>未找到相关技能</Empty>}
                </div>
              )}
            </div>
          </div>
          {mode === 'list' ? (
            <div className="chapter-grid">
              {[...new Set(results.map((t) => t.chapter))].map((c) => (
                <section key={c} className="stack">
                  <h3>{c}</h3>
                  <div className="row wrap">
                    {results
                      .filter((t) => t.chapter === c)
                      .map((t) => (
                        <button
                          className={selected === t.id ? 'selected' : ''}
                          key={t.id}
                          onClick={() => choose(t.id)}
                        >
                          {t.title}
                          <Badge
                            tone={d.skills[t.id].lessonDone ? 'ok' : statusTone(d.skills[t.id].status)}
                          >
                            {d.skills[t.id].lessonDone ? '课程已完成' : d.skills[t.id].status}
                          </Badge>
                        </button>
                      ))}
                  </div>
                </section>
              ))}
            </div>
          ) : (
            <Graph
              items={show}
              selected={active.id}
              choose={choose}
              compact={mode === 'personal'}
              description={explain}
            />
          )}
          <div className="map-bottom">
            {reason ? (
              <div className="small">{reason}</div>
            ) : (
              <div className="row wrap">
                {catalog.states.map((status) => (
                  <span className={'row tight legend ' + statusTone(status)} key={status}>
                    <StatusDot status={status} />
                    {status}
                  </span>
                ))}
                <small className="muted push">点连线看原因，拖动画布移动</small>
              </div>
            )}
          </div>
        </section>
        <InspectSkill item={active} choose={choose} />
      </div>
      <GoalReport
        onSelect={(id) => {
          choose(id)
          change('personal')
          window.scrollTo(0, 0)
        }}
      />
      <section className="card map-directions stack">
        <h2>接下来可以学</h2>
        <div className="row wrap">
          {d.tasks.map((t, i) => (
            <button
              key={t.ref}
              onClick={() => {
                choose(t.skill || start)
                change('personal')
              }}
            >
              <small>0{i + 1}</small>
              {t.title}
              <ChevronRight />
            </button>
          ))}
        </div>
        {d.skills[active.id] && (
          <p className="muted">
            {d.tasks.find((t) => t.skill === active.id)?.reason ||
              '可以跳学或设为当前专题，已完成的课程和代码会一直保留。'}
          </p>
        )}
      </section>
      {asking && (
        <Modal wide title="讨论我的学习路线" onClose={() => ask(false)}>
          <div className="teacher-frame">
            <Teacher
              scope="map"
              subject={active.id}
              title={active.title}
              onLesson={study}
              onProblem={work}
              materials={d.tasks.map((t) => ({ kind: 'skills', label: t.title, text: t.reason }))}
            />
          </div>
        </Modal>
      )}
    </>
  )
}

export function GrowthPage() {
  const { dashboard, catalog } = useSite()
  const d = dashboard!,
    g = d.growth
  const icons = [Target, Brain, GitBranch]
  return (
    <>
      <Heading title="我的成长" sub="经验记录你的投入。所有课程和工具始终开放。">
        <button onClick={() => go('map')}>
          <GitBranch />
          学习地图
        </button>
      </Heading>
      <div className="growth-layout">
        <div className="growth-left stack">
          <div className="level-card row">
            <div className="level-seal">
              <Medal />
              <strong>{g.level}</strong>
            </div>
            <div className="grow">
              <div className="between">
                <h2>等级 {g.level}</h2>
                <span>{g.xp} XP</span>
              </div>
              <progress value={g.xp % g.perLevel} max={g.perLevel} />
              <p>距离下一级还有 {g.perLevel - (g.xp % g.perLevel)} XP</p>
            </div>
          </div>
          <div className="card stack">
            <h2>成就徽章</h2>
            <div className="medal-grid">
              {g.badges.map((b, i) => {
                const Icon = icons[i]
                return (
                  <div key={b.name} className={'milestone ' + (b.earned ? 'won' : '')}>
                    <div className="emblem">
                      <Icon />
                    </div>
                    <h3>{b.name}</h3>
                    <Badge tone={b.earned ? 'ok' : ''}>{b.earned ? '已获得' : '未获得'}</Badge>
                    <p>{b.condition}</p>
                    {b.attempts.map((a) => (
                      <button key={a} className="link" onClick={() => go('review', a)}>
                        证据 #{a}
                      </button>
                    ))}
                    {b.earned && b.ref && !b.attempts.length && (
                      <button
                        className="link"
                        onClick={() => go('work', b.ref!, b.run ? 'run-' + b.run : undefined)}
                      >
                        查看反例
                      </button>
                    )}
                  </div>
                )
              })}
            </div>
            <h3>专题徽章</h3>
            <div className="row wrap">
              {g.topics.length ? (
                g.topics.map((k) => (
                  <button key={k} onClick={() => go('map', k)}>
                    <Award />
                    {lessonName(catalog, k)}
                  </button>
                ))
              ) : (
                <p className="muted">独立做出不同的题，能说清原因，隔天再试也会做，就能点亮专题徽章。</p>
              )}
            </div>
          </div>
          <section className="card stack">
            <h2>成长时间线</h2>
            {g.events.length ? (
              g.events.map((item) => (
                <div key={item.id} className="row score-row">
                  <span className="tile-symbol">
                    <Star />
                  </span>
                  <div className="grow">
                    <strong>{item.reason}</strong>
                    <p className="small muted">
                      {dateTime(item.date)} · 规则 v{item.version}
                    </p>
                  </div>
                  <button
                    className="link"
                    onClick={() =>
                      item.attempt
                        ? go('review', item.attempt)
                        : item.rule === 'lesson'
                          ? study(item.ref)
                          : go('work', item.ref, item.run ? 'run-' + item.run : undefined)
                    }
                  >
                    {d.problemNames[item.ref] || d.privateNames[item.ref] || lessonName(catalog, item.ref)}
                  </button>
                  <strong className="accent">+{item.points} XP</strong>
                </div>
              ))
            ) : (
              <Empty>完成第一次课程理解检查后，你的记录将出现在这里。</Empty>
            )}
          </section>
        </div>
        <div className="stack">
          <div className="card stack">
            <h2>本周可选挑战</h2>
            <p className="muted">跨专题选择没做过的练习。开始时会收起旧稿和提示，不提前揭示解法。</p>
            {d.challenge.map((item, i) => (
              <button key={item.id} onClick={() => beginCheck(item.id).catch(fail)}>
                <Shuffle />
                挑战 {i + 1} · 约 {item.minutes} 分钟 <ArrowRight className="push" />
              </button>
            ))}
            {!d.challenge.length && <Empty>新变式已用完，先看看待复习内容。</Empty>}
          </div>
          <div className="card stack">
            <div className="between">
              <h2>经验规则</h2>
              <Badge>版本 {g.rules.version}</Badge>
            </div>
            {g.rules.items.map(({ label: t, points: v }) => (
              <div className="between" key={t}>
                <span className="muted">{t}</span>
                <strong>+{v}</strong>
              </div>
            ))}
            <p className="small muted">重复运行、调用 AI 和对拍轮数不计分。求助、休息或失败都不扣分。</p>
          </div>
        </div>
      </div>
    </>
  )
}
