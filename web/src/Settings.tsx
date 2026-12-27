import { useState, type FormEvent } from 'react'
import {
  ArrowRight,
  Bot,
  Brain,
  CodeXml,
  DatabaseBackup,
  KeyRound,
  Laptop,
  Plus,
  Settings2,
  Shield,
  Ticket,
  Users,
} from 'lucide-react'
import { post } from './api'
import { Archive } from './Archive'
import { RewardsAdmin } from './GoalReport'
import { AIAdmin } from './tutor'
import { LanguageAdmin, runLanguages, type RunStatus, type LangID } from './runs'
import {
  Badge,
  Banner,
  CopyButton,
  dateTime,
  fail,
  flash,
  go,
  Heading,
  Load,
  Modal,
  msg,
  Toggle,
  useData,
} from './ui'
import { useSite } from './site'
import type { Prefs } from './types'
import './settings.css'

type Device = { id: string; label: string; last: string; expires: string; current: boolean }
type Account = { id: number; username: string; is_staff: boolean; is_active: boolean; date_joined: string }
type TicketInfo = { token: string; expires: string; id: number }
type AdminInfo = {
  users: Account[]
  tickets: { id: number; subject_id: number | null; expires_at: string }[]
  audit: { user_id: number | null; action: string; created_at: string }[]
}

function Security() {
  const { data, error, refresh } = useData<{ items: Device[] }>('/auth/devices')
  const [err, issue] = useState('')
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const values = Object.fromEntries(new FormData(e.currentTarget))
    if (values.password !== values.confirm) {
      issue('两次输入的新密码不同。')
      return
    }
    try {
      await post('/auth/password', values)
      window.dispatchEvent(new Event('cb:expired'))
      flash('已修改密码，请重新登录。')
    } catch (e) {
      issue(msg(e))
    }
  }
  const revoke = (device: string) =>
    post('/auth/devices', { device })
      .then(() => {
        refresh()
        flash('已撤销设备会话')
      })
      .catch(fail)
  return (
    <div className="stack">
      <div className="card stack">
        <div className="section-head">
          <h2>
            <Laptop />
            设备会话
          </h2>
          <button onClick={() => revoke('others')}>退出其他设备</button>
        </div>
        {!data ? (
          <Load error={error} />
        ) : (
          data.items.map((d) => (
            <div className="between wrap divide" key={d.id}>
              <div>
                <strong>{d.label}</strong>
                <p className="muted small">
                  上次活跃 {dateTime(d.last)} · 最迟 {dateTime(d.expires)} 到期
                </p>
              </div>
              {d.current ? (
                <Badge tone="ok">当前设备</Badge>
              ) : (
                <button className="negative" onClick={() => revoke(d.id)}>
                  撤销
                </button>
              )}
            </div>
          ))
        )}
      </div>
      <form className="card stack" onSubmit={submit}>
        <h2>修改密码</h2>
        <label>
          当前密码
          <input name="current" type="password" required autoComplete="current-password" />
        </label>
        <div className="form-grid">
          <label>
            新密码
            <input
              name="password"
              type="password"
              autoComplete="new-password"
              required
              minLength={12}
              maxLength={256}
            />
          </label>
          <label>
            再次输入
            <input name="confirm" type="password" autoComplete="new-password" required />
          </label>
        </div>
        {err && <Banner>{err}</Banner>}
        <div className="between wrap">
          <small className="muted">至少 12 个字符，修改后所有设备均需重新登录。</small>
          <button className="primary">确认修改</button>
        </div>
      </form>
    </div>
  )
}
function Preferences() {
  const { user, catalog, preferences, reload } = useSite()
  const { data } = useData<RunStatus>('/runs/status')
  const [goal, target] = useState(user.goal),
    [focus, setFocus] = useState(user.focus),
    [intervals, days] = useState(user.intervals.join(', '))
  const [language, lang] = useState<LangID>(user.language),
    [prefs, update] = useState<Prefs>(user.prefs),
    [minutes, time] = useState(user.minutes)
  const languages = data?.languages.length ? data.languages : ['cpp17' as LangID]
  async function save() {
    const list = intervals
      .split(/[,， ]+/)
      .filter(Boolean)
      .map(Number)
    const { lastTabs, ...rest } = prefs
    const patch: Partial<import('./types').User> = { goal, focus, minutes, intervals: list, prefs: rest }
    if (languages.includes(language)) patch.language = language
    await preferences(patch)
    reload()
    flash('设置已同步')
  }
  return (
    <div className="stack">
      <div className="card stack">
        <h2>目标与复习</h2>
        <div className="form-grid">
          <label>
            学习目标
            <select value={goal} onChange={(e) => target(e.target.value)}>
              {Object.entries(catalog.goals).map(([k, label]) => (
                <option key={k} value={k} disabled={k === 'advanced'}>
                  {label}
                  {k === 'advanced' ? ' · 规划中' : ''}
                </option>
              ))}
            </select>
          </label>
          <label>
            当前专题
            <select value={focus} onChange={(e) => setFocus(e.target.value)}>
              <option value="">由建议选择</option>
              {catalog.lessons.map((l) => (
                <option key={l.id} value={l.id}>
                  {l.title}
                </option>
              ))}
            </select>
          </label>
          <label>
            默认时长（分钟）
            <input
              type="number"
              min={1}
              max={720}
              value={minutes}
              onChange={(e) => time(+e.target.value)}
            />
          </label>
          <label>
            复习间隔（天，逗号分隔）
            <input value={intervals} onChange={(e) => days(e.target.value)} />
          </label>
        </div>
        <p className="muted small">更改目标时保留草稿和所有技能记录。长期记忆由你单独维护。</p>
      </div>
      <div className="card stack">
        <div className="section-head">
          <h2>工作台与外观</h2>
          <a className="small" href="/THIRD_PARTY_NOTICES.txt" rel="noreferrer" target="_blank">
            开源组件许可
          </a>
        </div>
        <div className="form-grid">
          <label>
            默认语言
            <select value={language} onChange={(e) => lang(e.target.value as LangID)}>
              {[...new Set([...languages, language])].map((l) => (
                <option key={l} value={l} disabled={!languages.includes(l)}>
                  {runLanguages[l]}
                  {!languages.includes(l) ? ' · 暂不可运行' : ''}
                </option>
              ))}
            </select>
          </label>
          <label>
            配色
            <select
              value={prefs.theme || 'system'}
              onChange={(e) => update({ ...prefs, theme: e.target.value as Prefs['theme'] })}
            >
              <option value="system">跟随系统</option>
              <option value="light">浅色</option>
              <option value="dark">深色</option>
            </select>
          </label>
          <label>
            代码字号
            <input
              type="number"
              value={prefs.font ?? 15}
              min={11}
              max={28}
              onChange={(e) => update({ ...prefs, font: +e.target.value })}
            />
          </label>
          <label>
            缩进空格
            <select
              value={prefs.indent ?? 4}
              onChange={(e) => update({ ...prefs, indent: +e.target.value })}
            >
              {[2, 4, 8].map((k) => (
                <option key={k}>{k}</option>
              ))}
            </select>
          </label>
        </div>
        <div className="row wrap">
          {(
            [
              ['reduceMotion', '减少动画', false],
              ['levelNotices', '升级提醒', true],
              ['wrap', '代码换行', false],
              ['lineNumbers', '显示行号', true],
            ] as const
          ).map(([k, t, defaultValue]) => (
            <Toggle
              key={k}
              label={t}
              value={prefs[k] ?? defaultValue}
              onChange={(v) => update({ ...prefs, [k]: v })}
            />
          ))}
        </div>
        <div className="between wrap">
          <button className="link" onClick={() => go('notebook')}>
            管理个人模板与片段
            <ArrowRight />
          </button>
          <button className="primary" onClick={() => save().catch(fail)}>
            保存设置
          </button>
        </div>
      </div>
    </div>
  )
}

export function SettingsPage({ section }: { section?: string }) {
  const { user } = useSite()
  return (
    <>
      <Heading title="个人设置" sub={'当前账号 · ' + user.username} />
      <div className="prefs-layout">
        <div className="card stack tight prefs-tabs">
          <button className={!section ? 'selected' : 'ghost'} onClick={() => go('settings')}>
            <Settings2 />
            学习偏好
          </button>
          <button
            className={section === 'security' ? 'selected' : 'ghost'}
            onClick={() => go('settings', 'security')}
          >
            <Shield />
            账号安全
          </button>
          <button
            className={section === 'archive' ? 'selected' : 'ghost'}
            onClick={() => go('settings', 'archive')}
          >
            <DatabaseBackup />
            个人归档
          </button>
          <button className="ghost" onClick={() => go('memory')}>
            <Brain />
            长期记忆
          </button>
        </div>
        {section === 'archive' ? <Archive /> : section === 'security' ? <Security /> : <Preferences />}
      </div>
    </>
  )
}

function Accounts() {
  const { data, error, refresh } = useData<AdminInfo>('/admin/accounts')
  const [issued, display] = useState<TicketInfo>(),
    [target, who] = useState<Account>(),
    [ttl, time] = useState(1440)
  const [form, open] = useState(false),
    [busy, set] = useState(false)
  const invite = (person?: Account) => {
    who(person)
    time(person ? 30 : 1440)
    display(undefined)
    open(true)
  }
  async function command(action: string, id?: number) {
    if (busy) return
    if (action === 'disable' && !window.confirm('停用账号会撤销全部设备会话和正在生成的回答，是否继续？'))
      return
    set(true)
    try {
      const result = await post<TicketInfo>('/admin/manage', { action, id, minutes: ttl })
      if (result.token) display(result)
      else flash('设置已更新')
      refresh()
    } catch (e) {
      fail(e)
    } finally {
      set(false)
    }
  }
  if (!data) return <Load error={error} retry={refresh} />
  return (
    <div className="stack">
      <div className="card stack">
        <div className="section-head">
          <h2>站内账号</h2>
          <button className="primary" onClick={() => invite()}>
            <Plus />
            签发邀请
          </button>
        </div>
        <div className="scroll-x">
          <table>
            <thead>
              <tr>
                <th>用户名</th>
                <th>角色</th>
                <th>状态</th>
                <th>加入时间</th>
                <th>管理</th>
              </tr>
            </thead>
            <tbody>
              {data.users.map((member) => (
                <tr key={member.id}>
                  <td>
                    <strong>{member.username}</strong>
                  </td>
                  <td>{member.is_staff ? '管理员' : '成员'}</td>
                  <td>
                    <Badge tone={member.is_active ? 'ok' : 'bad'}>
                      {member.is_active ? '启用中' : '已停用'}
                    </Badge>
                  </td>
                  <td>{dateTime(member.date_joined)}</td>
                  <td>
                    {member.is_staff ? (
                      '—'
                    ) : (
                      <div className="row">
                        <button disabled={!member.is_active} onClick={() => invite(member)}>
                          <KeyRound />
                          重置码
                        </button>
                        <button
                          className={member.is_active ? 'negative' : ''}
                          onClick={() => command(member.is_active ? 'disable' : 'enable', member.id)}
                        >
                          {member.is_active ? '停用' : '启用'}
                        </button>
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
      <section className="card stack">
        <h2>待使用的凭证</h2>
        <small className="muted">邀请码与重置码仅签发时显示一次。请通过可信渠道交给本人。</small>
        {data.tickets.map((t) => (
          <div className="between wrap divide" key={t.id}>
            <div className="row">
              <Ticket />#{t.id} ·{' '}
              {t.subject_id
                ? '重置 · ' + data.users.find((u) => u.id === t.subject_id)?.username
                : '一次性邀请'}
            </div>
            <span className="muted">{dateTime(t.expires_at)} 到期</span>
            <button className="negative" onClick={() => command('revoke', t.id)}>
              撤销
            </button>
          </div>
        ))}
        {!data.tickets.length && <p className="muted">暂无生效中的凭证。</p>}
      </section>
      <details className="card">
        <summary>最近的安全与管理操作</summary>
        {data.audit.map((item, i) => (
          <div className="between divide" key={i}>
            <span className="mono">{item.action}</span>
            <span className="muted">
              {item.user_id ? '账号 #' + item.user_id : '未登录'} · {dateTime(item.created_at)}
            </span>
          </div>
        ))}
      </details>
      {form && (
        <Modal
          title={target ? '重置账号 · ' + target.username : '签发一次性邀请'}
          onClose={() => {
            display(undefined)
            open(false)
          }}
        >
          {issued ? (
            <div className="stack">
              <Banner>关闭后将无法重新查看，请仅交给受邀人或账号本人。</Banner>
              <code className="codebox">{issued.token}</code>
              <div className="between">
                <span>{dateTime(issued.expires)} 到期</span>
                <CopyButton text={issued.token} label="复制凭证" />
              </div>
            </div>
          ) : (
            <div className="stack">
              <label>
                有效分钟数
                <input
                  type="number"
                  value={ttl}
                  min={1}
                  max={target ? 60 : 10080}
                  onChange={(e) => time(+e.target.value)}
                />
              </label>
              <button
                className="primary"
                disabled={busy}
                onClick={() => command(target ? 'reset' : 'invite', target?.id)}
              >
                生成{target ? '重置码' : '邀请码'}
              </button>
            </div>
          )}
        </Modal>
      )}
    </div>
  )
}

export function AdminPage({ section }: { section?: string }) {
  return (
    <>
      <Heading title="管理中心" sub="管理访问权限与运行环境。成员的私有资料仅本人可见。" />
      <div className="bar-tabs admin-tabs">
        <button className={!section ? 'active' : ''} onClick={() => go('admin')}>
          <Users />
          账号与邀请
        </button>
        <button className={section === 'ai' ? 'active' : ''} onClick={() => go('admin', 'ai')}>
          <Bot />
          AI 与额度
        </button>
        <button
          className={section === 'languages' ? 'active' : ''}
          onClick={() => go('admin', 'languages')}
        >
          <CodeXml />
          语言与运行环境
        </button>
        <button className={section === 'rewards' ? 'active' : ''} onClick={() => go('admin', 'rewards')}>
          <Settings2 />
          成长规则
        </button>
      </div>
      {section === 'ai' ? (
        <AIAdmin />
      ) : section === 'languages' ? (
        <LanguageAdmin />
      ) : section === 'rewards' ? (
        <RewardsAdmin />
      ) : (
        <Accounts />
      )}
    </>
  )
}
