import { useEffect, useState } from 'react'
import {
  ArrowRight,
  BookMarked,
  Bot,
  CheckCheck,
  CodeXml,
  Pencil,
  Pin,
  Plus,
  RotateCcw,
} from 'lucide-react'
import { api, ApiError, post } from './api'
import {
  Badge,
  Banner,
  dateTime,
  Empty,
  fail,
  flash,
  go,
  Heading,
  Load,
  Markdown,
  Modal,
  msg,
  Query,
  study,
  Toggle,
  useData,
  work,
} from './ui'
import { beginCheck, launch, lessonName, plan, resolveTitle, useSite } from './site'
import { reviewMatches } from './practice'
import { Teacher } from './tutor'
import type { Attempt, Note, NoteDraft, Problem, Dashboard } from './types'
import { levels } from './tutor/types'
import { runLanguages } from './runs'
import './review.css'

const resultNames: Record<string, string> = {
  independent: '独立完成',
  assisted: '提示后完成',
  paused: '已暂停',
  open: '进行中',
  failed: '需要再练',
  converted: '已转练习',
  skipped: '已跳过',
  interrupted: '已中断',
  reported: '已记下',
}
const fallbackCauses: Record<string, string> = {
  reading: '读题偏差',
  idea: '思路',
  proof: '证明',
  monotonicity: '判定不单调',
  right: '重复值右端点',
  boundary: '边界',
  adjacent: '相邻关系',
  transform: '条件转计数',
  complexity: '复杂度',
  overflow: '整数溢出',
  implementation: '实现失误',
  initialization: '多测清空',
  testing: '测试不足',
  time: '机时分配',
  other: '还不确定',
}
const fallbackDims: Record<string, string> = {
  method: '识别方法',
  explain: '解释依据',
  implement: '写出实现',
  boundary: '处理边界',
  transfer: '迁移应用',
}
export function FinishForm({
  record,
  problem,
  done,
  flush,
}: {
  record: Attempt
  problem?: Problem
  done: (record: Attempt) => void
  flush?: () => Promise<number>
}) {
  const { catalog, activity, reviewDrafts } = useSite()
  const draft = reviewDrafts.get(record.id)
  const [base, setBase] = useState(record)
  const [edits, setEdits] = useState<Partial<Attempt>>(draft?.fields ?? {})
  const [conflict, compare] = useState<Attempt | undefined>(
    draft && draft.version !== record.reviewVersion ? record : undefined,
  )
  const row = { ...base, ...edits }
  const [touched, setTouched] = useState(!!draft),
    [busy, lock] = useState(false),
    [err, issue] = useState('')
  const change = (data: Partial<Attempt>) => {
    const next = { ...edits, ...data }
    for (const key of Object.keys(next) as (keyof Attempt)[]) {
      if (JSON.stringify(next[key]) === JSON.stringify(base[key])) delete next[key]
    }
    const dirty = Object.keys(next).length > 0
    if (dirty) reviewDrafts.set(record.id, { version: draft?.version ?? base.reviewVersion, fields: next })
    else reviewDrafts.delete(record.id)
    setEdits(next)
    setTouched(dirty)
  }
  function resolve(latest: Attempt, merge: boolean) {
    if (merge) reviewDrafts.set(record.id, { version: latest.reviewVersion, fields: edits })
    else {
      reviewDrafts.delete(record.id)
      setEdits({})
      setTouched(false)
    }
    setBase(latest)
    compare(undefined)
    issue('')
  }
  const causes = Object.keys(catalog.causes).length ? catalog.causes : fallbackCauses
  const dimensions = Object.keys(catalog.dimensions).length ? catalog.dimensions : fallbackDims
  const external = !!problem?.url || /^P\d+$|^\d+\/[A-Z]|^oj7:/.test(row.ref)
  const paper =
    problem?.kind === 'quiz' || row.verifiedBy.startsWith('quiz:') || row.groups.includes('理解检查')
  const submit = async (status = 'done') => {
    if (busy || conflict) return
    lock(true)
    issue('')
    try {
      if (flush) await flush()
      const saved = await post<Attempt>('/attempts/finish', {
        id: row.id,
        correct: !!base.finished,
        baseReview: base.reviewVersion,
        status,
        cause: row.cause,
        method: row.method,
        reflection: row.reflection,
        rating: row.rating || 'unsure',
        external: row.external,
        breaks: row.breaks,
        elapsed: row.elapsed || undefined,
        skills: activity.exam ? undefined : row.skills,
        dimensions: row.dimensions,
      })
      reviewDrafts.delete(record.id)
      done(saved)
    } catch (e) {
      if (e instanceof ApiError && e.code === 'changed_review') {
        try {
          compare(await api<Attempt>('/attempts/' + record.id))
        } catch (failure) {
          issue(msg(failure))
        }
      } else issue(msg(e))
    } finally {
      lock(false)
    }
  }
  return (
    <div className="stack finish-form" inert={busy}>
      <div className="row wrap">
        <Badge tone={row.verified ? 'ok' : 'warn'}>
          {row.verified
            ? paper
              ? '推演答对了'
              : '站内检测通过'
            : row.groups.length
              ? paper
                ? '这次没选对'
                : '部分用例没通过'
              : paper
                ? '还没作答'
                : '还没有通过记录'}
        </Badge>
        <Badge>{levels[row.help] || '没有使用提示'}</Badge>
        <small className="muted">{row.revisited ? '再次练习' : '首次练习'}</small>
      </div>
      {touched ? (
        <div className="between wrap small draft-hint">
          <span role="status">草稿暂存在这个标签页。刷新或退出前记得保存。</span>
          <button className="text" disabled={busy} onClick={() => resolve(conflict ?? base, false)}>
            放弃本页改动
          </button>
        </div>
      ) : (
        <p className="muted small">
          {row.verified ? '趁还记得，给下次的自己留一句提醒。' : '没做完也可以记下卡住的地方。'}
          {!paper && !row.verified && ' 样例和手记单独保存。'} 下面都可以选填。
        </p>
      )}
      {row.groups.length > 0 && !activity.exam && !paper && (
        <div className="small">没通过的用例组 · {row.groups.join('、')}</div>
      )}
      <div className="form-grid">
        <label>
          这次的感受
          <select value={row.rating || 'unsure'} onChange={(e) => change({ rating: e.target.value })}>
            <option value="unsure">还不确定</option>
            <option value="independent">我能自己做</option>
            <option value="hint">有提示就能做</option>
            <option value="forgot">想不起来了</option>
          </select>
        </label>
        <label>
          最早的卡点
          <select value={row.cause} onChange={(e) => change({ cause: e.target.value })}>
            <option value="">没有明显卡点</option>
            {Object.entries(causes).map(([k, label]) => (
              <option key={k} value={k}>
                {label}
              </option>
            ))}
          </select>
        </label>
        {external && (
          <label className="span">
            原站结果（手动记录）
            <select value={row.external} onChange={(e) => change({ external: e.target.value })}>
              {catalog.verdicts.map((k) => (
                <option key={k} value={k}>
                  {k || '暂不记录'}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      <label>
        你是怎么想的？
        <textarea
          rows={2}
          maxLength={600}
          value={row.method}
          placeholder="哪一步保证了正确性？"
          onChange={(e) => change({ method: e.target.value })}
        />
      </label>
      <div className="stack tight">
        <strong>哪些步骤是你自己完成的？</strong>
        <div className="row wrap">
          {Object.entries(dimensions).map(([k, t]) => (
            <Toggle
              key={k}
              label={t}
              value={row.dimensions.includes(k)}
              onChange={(v) =>
                change({ dimensions: v ? [...row.dimensions, k] : row.dimensions.filter((d) => d !== k) })
              }
            />
          ))}
        </div>
      </div>
      <label>
        下次做这类题，最想提醒自己什么？
        <textarea
          maxLength={10000}
          rows={2}
          value={row.reflection}
          onChange={(e) => change({ reflection: e.target.value })}
          placeholder="留下一个边界例子或具体提醒…"
        />
      </label>
      <details>
        <summary>
          调整用时和中断次数
          {row.elapsed ? ' · ' + Math.ceil(row.elapsed / 60) + ' 分钟' : ' · 默认自动计时'}
        </summary>
        <div className="form-grid">
          <label>
            用时（分钟）
            <input
              type="number"
              min={0}
              max={525600}
              value={row.elapsed ? Math.ceil(row.elapsed / 60) : ''}
              placeholder="默认按计时"
              onChange={(e) => change({ elapsed: Number(e.target.value) * 60 })}
            />
          </label>
          <label>
            中断次数
            <input
              type="number"
              value={row.breaks}
              min={0}
              max={10000}
              onChange={(e) => change({ breaks: Number(e.target.value) })}
            />
          </label>
        </div>
      </details>
      {!activity.exam && (
        <details>
          <summary>
            用到的知识点 · {row.skills.map((s) => lessonName(catalog, s)).join('、') || '选择'}
          </summary>
          <div className="row wrap">
            {catalog.lessons.map((l) => (
              <button
                className="small"
                key={l.id}
                aria-pressed={row.skills.includes(l.id)}
                onClick={() =>
                  change({
                    skills: row.skills.includes(l.id)
                      ? row.skills.filter((s) => s !== l.id)
                      : [...row.skills, l.id],
                  })
                }
              >
                {l.title}
              </button>
            ))}
          </div>
        </details>
      )}
      {err && <Banner>{err}</Banner>}
      {conflict && (
        <section role="alert" className="review-conflict stack tight">
          <strong>另一页改过这次复盘，请先核对已同步的内容</strong>
          <p>思路 · {conflict.method || '未填'}</p>
          <p>提醒 · {conflict.reflection || '未填'}</p>
          <p>
            卡点 · {causes[conflict.cause] || '未填'}　用时 {Math.ceil(conflict.elapsed / 60)} 分钟　中断{' '}
            {conflict.breaks} 次
          </p>
          <p>
            自评 ·{' '}
            {(
              { independent: '我能自己做', hint: '有提示就能做', forgot: '想不起来了' } as Record<
                string,
                string
              >
            )[conflict.rating] || '还不确定'}
            {conflict.external && ' · 原站 ' + conflict.external}
          </p>
          {!activity.exam && (
            <p>知识点 · {conflict.skills.map((k) => lessonName(catalog, k)).join('、') || '未填'}</p>
          )}
          <p>独立完成的步骤 · {conflict.dimensions.map((k) => dimensions[k]).join('、') || '未填'}</p>
          <small>合并会保留本页改过的字段，其他字段以已同步的内容为准。核对完再保存。</small>
          <div className="row wrap">
            <button onClick={() => resolve(conflict, true)}>合并本页改动</button>
            <button onClick={() => resolve(conflict, false)}>采用已同步的复盘</button>
          </div>
        </section>
      )}
      <div className="row wrap">
        {!row.verified && !row.finished && (
          <>
            <button onClick={() => submit('paused')} disabled={busy || !!conflict}>
              时间到了，保留进度
            </button>
            <button className="text" onClick={() => submit('skipped')} disabled={busy || !!conflict}>
              跳过
            </button>
          </>
        )}
        <button className="primary push" disabled={busy || !!conflict} onClick={() => submit()}>
          {base.finished ? '保存更正' : activity.exam ? '交卷并复盘' : '保存复盘'}
          <CheckCheck />
        </button>
      </div>
    </div>
  )
}

export function AttemptModal({
  id,
  problem,
  close,
  done,
  flush,
}: {
  id: number
  problem: Problem
  close: () => void
  done: (r: Attempt) => void
  flush: () => Promise<number>
}) {
  const state = useData<Attempt>('/attempts/' + id)
  const { reviewDrafts } = useSite()
  const dismiss = () => {
    if (reviewDrafts.has(id)) flash('草稿暂存在这个标签页，重新打开复盘就能接着写。', 'info')
    close()
  }
  return (
    <Modal title={'练后复盘 · ' + problem.title} onClose={dismiss} wide>
      {state.data ? (
        <FinishForm record={state.data} problem={problem} done={done} flush={flush} />
      ) : (
        <Load error={state.error} />
      )}
    </Modal>
  )
}

type Solution = {
  solution: string[]
  mistake: string
  review: string
  code: string
  quiz?: { explanation: string; answer: number; options: string[] }
}
export function SolutionView({ refId, paper = false }: { refId: string; paper?: boolean }) {
  const [result, show] = useState<Solution>(),
    [busy, lock] = useState(false)
  const ask = async () => {
    lock(true)
    try {
      show(await post<Solution>('/help', { ref: refId, kind: 'solution' }))
    } catch (e) {
      fail(e)
    } finally {
      lock(false)
    }
  }
  if (!result)
    return (
      <button disabled={busy} onClick={ask}>
        <BookMarked />
        {paper ? '查看完整解析' : '查看完整解析与参考实现'}
      </button>
    )
  return (
    <div className="stack answer">
      <h3>逐步解析</h3>
      {result.solution.map((p, i) => (
        <Markdown key={i} text={i + 1 + '. ' + p} />
      ))}
      {result.quiz && (
        <p>
          正确选项 · {result.quiz.options[result.quiz.answer]}。{result.quiz.explanation}
        </p>
      )}
      <Banner>{result.mistake}</Banner>
      <strong>复盘问题</strong>
      <p>{result.review}</p>
      {result.code && (
        <details>
          <summary>GNU++17 参考实现</summary>
          <pre className="codebox">{result.code}</pre>
        </details>
      )}
    </div>
  )
}

function RecordCard({ row, d, name, paper }: { row: Attempt; d: Dashboard; name: string; paper: boolean }) {
  const { catalog, reload, reviewDrafts } = useSite()
  const [editing, edit] = useState(false),
    [teacher, ask] = useState(false)
  const next = d.tasks[0]
  const local = catalog.lessons.find((l) => [l.guided, ...l.variants].includes(row.ref))
  const fresh = local?.variants.find((k) => !d.seen.includes(k))
  return (
    <section className="card stack record-card">
      <div className="between wrap">
        <Badge tone={row.status === 'independent' ? 'ok' : row.status === 'failed' ? 'warn' : 'info'}>
          {resultNames[row.status]}
        </Badge>
        <small className="muted">
          {dateTime(row.finished || row.created)} · #{row.id}
        </small>
      </div>
      <h2>{name}</h2>
      <div className="row wrap">
        <button className="primary" onClick={() => work(row.ref)}>
          <CodeXml />
          回到题目
        </button>
        {!!local && (
          <button onClick={() => beginCheck(row.ref).catch(fail)}>
            <RotateCcw />
            无提示重做
          </button>
        )}
        <button onClick={() => ask(true)}>
          <Bot />问 AI 老师
        </button>
        <button className="ghost" onClick={() => edit(!editing)}>
          <Pencil />
          {editing
            ? '收起'
            : reviewDrafts.has(row.id)
              ? '继续填写'
              : row.finished
                ? '纠正记录'
                : '补充复盘'}
        </button>
      </div>
      {editing ? (
        <FinishForm
          record={row}
          done={() => {
            edit(false)
            reload()
            flash('复盘已保存，今天的建议也更新了')
          }}
        />
      ) : (
        <>
          <div className="summary-grid">
            <div>
              <small>{paper ? '推演结果' : '站内检测'}</small>
              <strong>
                {row.verified
                  ? paper
                    ? '回答正确'
                    : '通过'
                  : row.groups.length
                    ? paper
                      ? '没有答对'
                      : '有用例没通过'
                    : paper
                      ? '还没作答'
                      : '还没有通过记录'}
              </strong>
            </div>
            {!local && (
              <div>
                <small>原站手记</small>
                <strong>{row.external || '未记录'}</strong>
              </div>
            )}
            <div>
              <small>这次用过的帮助</small>
              <strong>{levels[row.help]}</strong>
            </div>
            <div>
              <small>用时 / 中断</small>
              <strong>
                {row.finished
                  ? Math.ceil(row.elapsed / 60) + ' 分 / ' + row.breaks + ' 次'
                  : '练习还在进行'}
              </strong>
            </div>
          </div>
          {row.verifiedBy.startsWith('run:') && (
            <button className="link" onClick={() => go('work', row.ref, 'run-' + row.verifiedBy.slice(4))}>
              查看对应版本的检测结果 <ArrowRight />
            </button>
          )}
          <div className="row wrap">
            {row.skills.map((k) => (
              <button className="small" key={k} onClick={() => study(k)}>
                {lessonName(catalog, k)}
              </button>
            ))}
            {row.cause && <Badge tone="warn">{catalog.causes[row.cause]}</Badge>}
            {row.dimensions.map((k) => (
              <Badge key={k}>{catalog.dimensions[k]}</Badge>
            ))}
          </div>
          {row.groups.length > 0 && !paper && (
            <p className="muted">没通过的用例组 · {row.groups.join('、')}</p>
          )}
          {row.method && (
            <div className="stack tight">
              <h3>当时的想法</h3>
              <Markdown text={row.method} />
            </div>
          )}
          {row.reflection && (
            <div className="stack tight">
              <h3>我的复盘</h3>
              <Markdown text={row.reflection} />
            </div>
          )}
          {local && row.finished && <SolutionView key={row.id} refId={row.ref} paper={paper} />}
          {fresh && row.finished && (
            <button onClick={() => beginCheck(fresh).catch(fail)}>
              自己再试一道新题 <ArrowRight />
            </button>
          )}
          {next && !(next.kind === 'resume' && next.ref === row.ref) && (
            <div className="divide stack tight">
              <h3>下一步 · {next.title}</h3>
              <p className="muted">{next.reason}</p>
              <div className="row wrap">
                <button className="primary" onClick={() => launch(next).catch(fail)}>
                  开始这一步
                  <ArrowRight />
                </button>
                <button className="link" onClick={() => go('today')}>
                  查看今天的安排
                </button>
              </div>
            </div>
          )}
        </>
      )}
      {teacher && (
        <Modal title="复盘与讲题" wide onClose={() => ask(false)}>
          <div className="teacher-frame">
            <Teacher
              scope="review"
              subject={row.ref}
              title={name}
              materials={[
                { kind: 'notes', label: '我的解法与复盘', text: row.method + '\n' + row.reflection },
              ]}
              onProblem={work}
              onLesson={study}
              onReview={reload}
            />
          </div>
        </Modal>
      )}
    </section>
  )
}

export function Review({ initial }: { initial?: string }) {
  const { catalog, dashboard } = useSite()
  const d = dashboard!,
    week = d.growth.week
  const { data: bank } = useData<import('./types').Bank>('/problems')
  const title = (ref: string) =>
    bank?.local.find((p) => p.id === ref)?.title || resolveTitle(ref, catalog, d)
  const [filter, choose] = useState('all')
  const [search, find] = useState('')
  const [active, set] = useState(Number(initial) || 0)
  useEffect(() => {
    if (initial) set(+initial)
  }, [initial])
  const due = d.reviews.filter((t) => t.ready)
  const items = d.records.filter((x) => {
    if (search && !reviewMatches(x, title(x.ref), catalog.causes[x.cause] || '', search)) return false
    if (filter === 'wrong')
      return !!(
        x.cause ||
        x.groups.length ||
        x.status === 'failed' ||
        (x.external && x.external !== '未提交' && x.external !== 'AC')
      )
    if (filter === 'due') return due.some((t) => t.attempt === x.id)
    if (filter === 'todo')
      return (
        x.status === 'paused' ||
        x.status === 'assisted' ||
        x.status === 'failed' ||
        x.status === 'open' ||
        x.status === 'converted'
      )
    if (filter === 'all') return true
    return week[filter as keyof typeof week].includes(x.id)
  })
  const selected = items.find((r) => r.id === active) || items[0]
  return (
    <>
      <Heading title="复盘" sub="上次卡在哪里？翻翻当时的思路，或者选一道题重新试试。">
        <button onClick={() => go('notebook')}>
          <BookMarked />
          个人手册
        </button>
        <button onClick={() => go('contest')}>比赛记录</button>
      </Heading>
      <div className="week-cards">
        {(
          [
            ['first', '本周首次独立'],
            ['assisted', '提示后完成'],
            ['recall', '隔天独立重做'],
            ['due', '到期复习'],
          ] as const
        ).map(([k, label]) => (
          <button key={k} aria-pressed={filter === k} onClick={() => choose(filter === k ? 'all' : k)}>
            <span>{label}</span>
            <strong>{k === 'due' ? due.length : week[k].length}</strong>
          </button>
        ))}
      </div>
      <div className="review-grid">
        <aside className="stack">
          <div className="card stack">
            <div className="bar-tabs">
              {[
                ['all', '全部'],
                ['wrong', '错题本'],
                ['todo', '待补题'],
                ['due', '复习'],
              ].map(([k, t]) => (
                <button key={k} className={filter === k ? 'active' : ''} onClick={() => choose(k)}>
                  {t}
                </button>
              ))}
            </div>
            <Query value={search} onChange={find} placeholder="搜索复盘、题名或卡点" />
            <div className="record-list">
              {!items.length && (
                <Empty>
                  {search ? '没有找到，换个关键词试试。' : '这里还没有练习记录。'}
                  {search && (
                    <button className="link" onClick={() => find('')}>
                      清空搜索
                    </button>
                  )}
                </Empty>
              )}
              {items.map((row) => (
                <button
                  className={selected?.id === row.id ? 'selected' : ''}
                  key={row.id}
                  onClick={() => set(row.id)}
                >
                  <strong className="truncate">{title(row.ref)}</strong>
                  <span className="small muted">
                    {row.date} · {resultNames[row.status]} {row.cause && ' · ' + catalog.causes[row.cause]}
                  </span>
                </button>
              ))}
            </div>
          </div>
          <div className="card stack">
            <h3>复习安排</h3>
            {!d.reviews.length && <p className="muted">完成练习后，会在这里安排间隔复习。</p>}
            {d.reviews.map((r) => (
              <div className="stack tight" key={r.ref}>
                <div className="between">
                  <span className="truncate">{title(r.ref)}</span>
                  <Badge tone={r.ready ? 'warn' : ''}>{r.due}</Badge>
                </div>
                <div className="row">
                  {bank?.local.some((p) => p.id === r.ref) ? (
                    <button className="link" onClick={() => beginCheck(r.ref).catch(fail)}>
                      无提示重做
                    </button>
                  ) : (
                    <button className="link" onClick={() => work(r.ref)}>
                      回到题目
                    </button>
                  )}
                  <button
                    className="text"
                    onClick={() =>
                      plan(
                        r.ref,
                        bank?.local.some((p) => p.id === r.ref) ? 'review' : 'problem',
                        'defer',
                        Math.max(1, Math.ceil((Date.parse(r.due) - Date.parse(d.today)) / 86400000) + 1),
                      ).catch(fail)
                    }
                  >
                    推迟一天
                  </button>
                </div>
              </div>
            ))}
          </div>
          {!!d.plan.length && (
            <div className="card stack">
              <h3>已安排</h3>
              {d.plan.map((p) => (
                <div key={p.id} className="between">
                  <button
                    className="link"
                    onClick={() =>
                      p.kind === 'lesson'
                        ? study(p.ref)
                        : ['review', 'check'].includes(p.intent)
                          ? beginCheck(p.ref).catch(fail)
                          : work(p.ref)
                    }
                  >
                    {p.pinned && <Pin />}
                    {title(p.ref)}
                  </button>
                  <button
                    className="text"
                    onClick={() =>
                      plan(
                        p.ref,
                        p.kind === 'lesson' ? 'lesson' : 'problem',
                        p.until ? 'resume' : 'remove',
                      ).catch(fail)
                    }
                  >
                    {p.until ? '恢复' : '移除'}
                  </button>
                </div>
              ))}
            </div>
          )}
        </aside>
        {selected ? (
          <RecordCard
            key={selected.id}
            row={selected}
            name={title(selected.ref)}
            d={d}
            paper={
              bank?.local.find((p) => p.id === selected.ref)?.kind === 'quiz' ||
              selected.verifiedBy.startsWith('quiz:')
            }
          />
        ) : (
          <div className="card">
            <Empty>
              {d.records.length
                ? '没有符合条件的练习。'
                : '还没开始练习。可以先挑一道推演题，不用准备代码。'}
              {d.records.length ? (
                <button
                  onClick={() => {
                    choose('all')
                    find('')
                  }}
                >
                  查看全部练习
                </button>
              ) : (
                <button onClick={() => go('bank')}>前往题库</button>
              )}
            </Empty>
          </div>
        )}
      </div>
    </>
  )
}

const category: Record<string, string> = {
  note: '笔记',
  review: '复盘卡',
  template: '模板',
  snippet: '代码片段',
  bookmark: '收藏',
  scratch: '思路草稿',
}
export function Notes({ problem, snapshot }: { problem?: Problem; snapshot?: number }) {
  const { catalog, user, noteDrafts } = useSite()
  const key = problem?.id ?? ''
  const { data, error, refresh } = useData<{ items: Note[] }>(
    '/notebook' + (problem ? '?ref=' + encodeURIComponent(problem.id) : ''),
  )
  const [active, setActive] = useState<NoteDraft | undefined>(() => noteDrafts.get(key))
  const [q, type] = useState(''),
    [tab, filter] = useState('')
  const [err, issue] = useState('')
  const [busy, lock] = useState(false)
  const [stale, conflict] = useState(false)
  function edit(next?: NoteDraft) {
    if (next && active) noteDrafts.set(key, next)
    if (!next) noteDrafts.delete(key)
    setActive(next)
    issue('')
    if (!next) conflict(false)
  }
  async function write(remove = false) {
    if (!active || busy) return
    lock(true)
    try {
      const item =
        stale && !remove
          ? {
              ...active,
              category: active.category === 'bookmark' ? 'note' : active.category,
              id: undefined,
              version: undefined,
              title: active.title.slice(0, 174) + ' · 副本',
            }
          : active
      await post('/notebook', { ...item, delete: remove })
      edit(undefined)
      refresh()
      flash(remove ? '已删除' : '已保存至个人手册')
    } catch (e) {
      if (e instanceof ApiError && (e.status === 409 || e.status === 404) && active.id) {
        conflict(true)
        refresh()
        issue('原笔记已在其他页面修改或删除。可以另存一份，保留本页的内容。')
      } else issue(msg(e))
    } finally {
      lock(false)
    }
  }
  if (!data && !active) return <Load error={error} retry={refresh} />
  const notes = (data?.items || []).filter(
    (n) =>
      (!tab || n.category === tab) &&
      (n.title + n.body + n.ref + lessonName(catalog, n.lesson)).toLowerCase().includes(q.toLowerCase()),
  )
  return (
    <div className="stack">
      <div className="row wrap">
        <div className="grow">
          <Query value={q} onChange={type} placeholder="搜索标题、标签和正文" />
        </div>
        <select aria-label="手册类型" value={tab} onChange={(e) => filter(e.target.value)}>
          <option value="">全部类型</option>
          {Object.entries(category).map(([k, v]) => (
            <option key={k} value={k}>
              {v}
            </option>
          ))}
        </select>
        <button
          disabled={!!active}
          onClick={() =>
            edit({
              category: tab && tab !== 'bookmark' ? tab : 'note',
              title: problem?.title || '',
              body: '',
              ref: problem?.id || '',
              lesson: problem?.lesson || '',
              snapshot: snapshot || null,
              language: user.language,
            })
          }
        >
          <Plus />
          新建
        </button>
      </div>
      {active ? (
        <div
          className="stack"
          inert={busy}
          onKeyDown={(event) => {
            if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') {
              event.preventDefault()
              event.stopPropagation()
              if (!event.nativeEvent.isComposing && !stale && active.title.trim()) void write()
            }
          }}
        >
          {err && <Banner>{err}</Banner>}
          {noteDrafts.has(key) && (
            <div className="draft-hint small">草稿暂存在这个标签页，保存后才能在其他设备看到。</div>
          )}
          <label>
            标题
            <input value={active.title} onChange={(e) => edit({ ...active, title: e.target.value })} />
          </label>
          <div className="row wrap">
            <label>
              类型
              <select
                value={active.category}
                onChange={(e) => edit({ ...active, category: e.target.value })}
              >
                {Object.entries(category).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
            </label>
            <label className="grow">
              关联课程
              <select
                value={active.lesson || ''}
                onChange={(e) => edit({ ...active, lesson: e.target.value })}
              >
                <option value="">无</option>
                {catalog.lessons.map((l) => (
                  <option key={l.id} value={l.id}>
                    {l.title}
                  </option>
                ))}
              </select>
            </label>
            <label>
              语言
              <select
                value={active.language || ''}
                onChange={(e) => edit({ ...active, language: e.target.value as Note['language'] })}
              >
                <option value="">通用</option>
                {Object.entries(runLanguages).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <label>
            关联模板
            <select
              value={active.template || ''}
              onChange={(e) => edit({ ...active, template: e.target.value ? +e.target.value : null })}
            >
              <option value="">无</option>
              {data?.items
                .filter((t) => t.category === 'template' && t.id !== active.id)
                .map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.title}
                  </option>
                ))}
            </select>
          </label>
          <textarea
            aria-label="手册正文"
            rows={11}
            placeholder="写下思路、反例或模板…"
            value={active.body}
            onChange={(e) => edit({ ...active, body: e.target.value })}
          />
          <div className="row wrap">
            <button
              className="primary"
              title="保存笔记 · Ctrl+S"
              disabled={!active.title.trim() || busy}
              onClick={() => write()}
            >
              {stale ? '另存为副本' : '保存'}
            </button>
            <button
              onClick={() => {
                if (!noteDrafts.has(key) || confirm('放弃这次没有保存的修改吗？')) edit(undefined)
              }}
            >
              取消
            </button>
            {active.id && !stale && (
              <button
                className="negative push"
                onClick={() => {
                  if (confirm('确认删除这条记录？')) void write(true)
                }}
              >
                删除
              </button>
            )}
          </div>
        </div>
      ) : notes.length ? (
        notes.map((n) => (
          <section key={n.id} className="note-entry stack">
            <div className="between">
              <h3>{n.category === 'bookmark' ? lessonName(catalog, n.lesson) : n.title}</h3>
              <button className="icon ghost" aria-label="编辑条目" onClick={() => edit(n)}>
                <Pencil />
              </button>
            </div>
            <div className="row wrap tight">
              <Badge>{category[n.category]}</Badge>
              <small className="muted">
                {dateTime(n.updated)} · v{n.version}
              </small>
            </div>
            {['template', 'snippet'].includes(n.category) ? (
              <pre className="codebox">{n.body}</pre>
            ) : (
              <Markdown text={n.body} />
            )}
            <div className="row wrap">
              {n.lesson && (
                <button className="link" onClick={() => study(n.lesson)}>
                  {lessonName(catalog, n.lesson)}
                </button>
              )}
              {n.ref && (
                <button className="link" onClick={() => work(n.ref)}>
                  关联题目
                </button>
              )}
              {n.snapshot && (
                <button
                  className="link"
                  onClick={() => go('work', n.ref || 'snapshot', 'snapshot-' + n.snapshot)}
                >
                  代码快照 #{n.snapshot}
                </button>
              )}
              {n.template && (
                <button
                  className="link"
                  onClick={() => type(data?.items.find((t) => t.id === n.template)?.title || '')}
                >
                  关联模板
                </button>
              )}
            </div>
          </section>
        ))
      ) : (
        <Empty>还没有匹配的内容。可以写笔记或保存个人代码模板。</Empty>
      )}
    </div>
  )
}
export function NotebookPage() {
  return (
    <>
      <Heading title="个人手册" sub="收藏课程、复盘卡和可重复使用的代码。">
        <button onClick={() => window.print()}>打印资料索引</button>
      </Heading>
      <div className="card">
        <Notes />
      </div>
    </>
  )
}
