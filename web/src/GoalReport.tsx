import { useState } from 'react'
import { ArrowRight, Flag } from 'lucide-react'
import { post } from './api'
import { Badge, Banner, fail, flash, Load, useData } from './ui'
import { lessonName, useSite } from './site'
import type { GrowthRules } from './types'

export function GoalReport({ onSelect }: { onSelect: (key: string) => void }) {
  const { user, dashboard, catalog, preferences, reload } = useSite()
  const state = dashboard!
  const [category, choose] = useState('')
  const byGap = (gap: string) => state.goalIds.filter((k) => state.skills[k].gap === gap)
  const verified = state.goalIds.filter((k) => state.skills[k].mastered)
  return (
    <section className="card stack map-directions">
      <div className="section-head">
        <h2>
          <Flag />
          {state.goalComplete ? '阶段回顾' : '这个目标学到哪了'}
        </h2>
        <span className="muted">{catalog.goals[user.goal]}</span>
      </div>
      {state.goalComplete && (
        <div className="predict stack tight">
          <strong>
            {state.verifiedGoal
              ? '换一道新题、隔天再做，你都能独立完成了。'
              : '这个阶段都学过了。其中 ' + verified.length + ' 项已通过独立练习和隔天重做，其余来自自评。'}
          </strong>
          <div className="row wrap">
            <span>可以保留当前目标继续复习，也可以切换到</span>
            <button
              onClick={() =>
                preferences({ goal: state.nextGoal, focus: '' })
                  .then(() => {
                    reload()
                    flash('已保留所有学习证据和草稿')
                  })
                  .catch(fail)
              }
            >
              {catalog.goals[state.nextGoal]}
              <ArrowRight />
            </button>
          </div>
        </div>
      )}
      <div className="row wrap">
        {['已能独立做', '自评已会', '还需练习', '待诊断', '课程待补充'].map((k) => (
          <button
            className="small"
            key={k}
            aria-pressed={category === k}
            onClick={() => choose(category === k ? '' : k)}
          >
            {k === '待诊断' ? '还没做题' : k} <Badge>{byGap(k).length}</Badge>
          </button>
        ))}
      </div>
      {category && (
        <div className="row wrap">
          {byGap(category).map((k) => (
            <button key={k} className="small" onClick={() => onSelect(k)}>
              {lessonName(catalog, k)}
              {state.skills[k].marked ? ' · 课程已完成' : state.skills[k].manual ? ' · 自评' : ''}
            </button>
          ))}
          {!byGap(category).length && <p className="muted">当前没有这一类技能。</p>}
        </div>
      )}
      <details>
        <summary>后续方向 · 规划中</summary>
        <p className="muted">
          树状数组、线段树、进阶图论、字符串算法、数论和进阶动态规划。未上线的课程不计入本阶段要求。
        </p>
      </details>
    </section>
  )
}

export function RewardsAdmin() {
  const { reload } = useSite()
  const { data, error, refresh } = useData<GrowthRules>('/admin/rewards')
  const [pending, change] = useState<Record<string, number>>({})
  const [busy, lock] = useState(false)
  if (!data) return <Load error={error} retry={refresh} />
  async function save() {
    if (!data || busy) return
    lock(true)
    try {
      const amounts = Object.fromEntries(data.items.map((i) => [i.id, pending[i.id] ?? i.points]))
      await post('/admin/rewards', { version: data.version, amounts })
      change({})
      refresh()
      reload()
      flash('成长规则已更新。历史经验保持原值。')
    } finally {
      lock(false)
    }
  }
  return (
    <section className="card stack">
      <div className="section-head">
        <h2>学习事件奖励</h2>
        <Badge>版本 {data.version}</Badge>
      </div>
      <Banner>
        每项可设 0–100 XP。更改只用于以后新达成的事件，不补发、重发或扣除已有经验。等级不限制学习权限。
      </Banner>
      <div className="form-grid">
        {data.items.map((i) => (
          <label key={i.id}>
            {i.label}
            <input
              type="number"
              min={0}
              max={100}
              value={pending[i.id] ?? i.points}
              onChange={(e) => change({ ...pending, [i.id]: Number(e.target.value) })}
            />
          </label>
        ))}
      </div>
      <div className="row">
        <button
          className="primary"
          onClick={() => save().catch(fail)}
          disabled={busy || !Object.keys(pending).length}
        >
          保存新规则
        </button>
        <button
          onClick={() => {
            refresh()
            change({})
          }}
        >
          重新载入
        </button>
      </div>
    </section>
  )
}
