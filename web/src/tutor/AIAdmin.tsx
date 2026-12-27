import { CircleCheck, KeyRound, Plug, Plus, RefreshCw } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, post } from '../api'
import { Issue, message, toggle } from './common'
import type { Account, AdminOverview, Forecast, ModelConfig } from './types'

const blank: ModelConfig = {
  id: 0,
  provider: '',
  name: '',
  protocol: 'chat',
  baseURL: '',
  keyRef: '',
  enabled: false,
  default: false,
  ready: false,
  stream: true,
  streamUsage: true,
  modernLimit: false,
  noStore: true,
  updated: '',
  context: 64000,
  output: 4096,
  timeout: 90,
}

function Limits({ value, onChange }: { value: Forecast; onChange: (next: Forecast) => void }) {
  const names: Record<keyof Forecast, string> = {
    daily_requests: '每日请求上限',
    monthly_requests: '每月请求上限',
    daily_tokens: '每日 token 预算',
    monthly_tokens: '每月 token 预算',
    concurrent: '并发上限',
    per_minute: '每分钟请求上限',
  }
  return (
    <>
      <div className="ai-fields">
        {(Object.keys(names) as (keyof Forecast)[]).map((key) => (
          <label key={key}>
            {names[key]}
            <input
              required
              type="number"
              min={key.endsWith('tokens') ? 0 : 1}
              max={key === 'concurrent' ? 32 : undefined}
              value={value[key]}
              onChange={(e) => onChange({ ...value, [key]: Number(e.target.value) })}
            />
          </label>
        ))}
      </div>
      <small>
        token 填 0
        表示仅限制请求数和单次输出。先按上下文和输出上限保守预留，用量缺失或中断时保留估算。无法保证精确金额上限。
      </small>
    </>
  )
}

interface Probe {
  tokens: number
  estimated: boolean
  answer: string
  steps: number | null
  checks: { label: string; found: boolean }[]
}

function ModelForm({ data, onSaved }: { data: AdminOverview; onSaved: (state: string) => void }) {
  const [draft, setDraft] = useState<ModelConfig>(data.models[0] || blank)
  const [saved, setSaved] = useState(draft)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [test, setTest] = useState<Probe>()
  const [hint, setHint] = useState('')
  const changed = draft !== saved
  function edit(patch: Partial<ModelConfig>) {
    setDraft({ ...draft, ...patch })
    setError('')
    setHint('')
    setTest(undefined)
  }
  function pick(row: ModelConfig) {
    setDraft(row)
    setSaved(row)
    setError('')
    setHint('')
    setTest(undefined)
  }
  async function save() {
    if (busy) return
    setBusy(true)
    setError('')
    setHint('')
    try {
      const { model, reset } = await post<{ model: ModelConfig; reset: boolean }>('/tutor/admin/model', {
        ...draft,
        id: draft.id || undefined,
      })
      pick(model)
      const note = reset ? '目标已变化，已撤销这个模型的旧授权。请重新选择成员。' : '模型配置已保存。'
      setHint(note)
      onSaved(note)
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }
  async function probe(purpose: 'probe' | 'quality') {
    if (!saved.id || changed || busy) return
    const cost = purpose === 'probe' ? Math.min(64, saved.output) : saved.output
    if (
      !window.confirm(
        '将使用 ' +
          saved.provider +
          ' 的 ' +
          saved.name +
          ' 发送固定测试材料，可能消耗额度。最大输出 ' +
          cost +
          ' token。继续？',
      )
    )
      return
    setBusy(true)
    setError('')
    setTest(undefined)
    setHint('')
    try {
      const response = await post<Probe>('/tutor/admin/probe', {
        model: saved.id,
        updated: saved.updated,
        requestId: crypto.randomUUID(),
        purpose,
        confirmed: true,
      })
      setTest(response)
      onSaved('测试请求已收到回答。')
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="ai-form card">
      <div className="ai-between">
        <h3>服务商与可选模型</h3>
        <button disabled={busy} onClick={() => pick(blank)}>
          <Plus size={15} />
          新配置
        </button>
      </div>
      {data.models.length > 0 && (
        <select
          aria-label="选择模型配置"
          value={draft.id}
          disabled={busy}
          onChange={(e) => pick(data.models.find((row) => row.id === Number(e.target.value)) || blank)}
        >
          <option value={0}>新增一个模型</option>
          {data.models.map((row) => (
            <option key={row.id} value={row.id}>
              {row.provider} · {row.name} · {row.protocol} · {row.enabled ? '已启用' : '已停用'}
              {row.default ? ' · 默认' : ''}
            </option>
          ))}
        </select>
      )}
      <form
        className="ai-form"
        onSubmit={(event) => {
          event.preventDefault()
          void save()
        }}
      >
        <div className="ai-fields">
          <label>
            服务商名称
            <input
              required
              maxLength={60}
              placeholder="教学服务"
              value={draft.provider}
              onChange={(e) => edit({ provider: e.target.value })}
            />
          </label>
          <label>
            模型 ID
            <input
              required
              maxLength={128}
              placeholder="按服务商提供的名称填写"
              value={draft.name}
              onChange={(e) => edit({ name: e.target.value })}
            />
          </label>
          <label className="ai-span">
            Base URL（含版本号）
            <input
              required
              maxLength={300}
              type="url"
              placeholder="https://api.example.org/v1"
              value={draft.baseURL}
              onChange={(e) => edit({ baseURL: e.target.value })}
            />
          </label>
          <label>
            协议
            <select
              value={draft.protocol}
              onChange={(e) => edit({ protocol: e.target.value as ModelConfig['protocol'] })}
            >
              <option value="chat">Chat Completions</option>
              <option value="responses">Responses</option>
            </select>
          </label>
          <label>
            服务端密钥引用
            <input
              required
              autoComplete="off"
              placeholder="如 TUTOR"
              pattern="[A-Z][A-Z0-9_]{0,47}"
              maxLength={48}
              value={draft.keyRef}
              onChange={(e) => edit({ keyRef: e.target.value })}
            />
          </label>
        </div>
        <div className="ai-note">
          <strong>
            <KeyRound size={14} /> 仅填写引用名，请勿在网页输入密钥原文
          </strong>
          <p>在 Web 服务端设置以下环境变量，重启后再启用。Base URL 必须与上方完全一致。</p>
          <code>
            CB_AI_{draft.keyRef || 'TUTOR'}_BASE_URL
            <br />
            CB_AI_{draft.keyRef || 'TUTOR'}_KEY
          </code>
          {saved.id > 0 && !changed && (
            <p>{saved.ready ? '已找到匹配的服务端密钥。' : '尚未绑定密钥，可先保留停用配置。'}</p>
          )}
        </div>
        <div className="ai-fields">
          <label>
            上下文上限（token）
            <input
              required
              type="number"
              min={2048}
              max={2000000}
              value={draft.context}
              onChange={(e) => edit({ context: Number(e.target.value) })}
            />
          </label>
          <label>
            单次输出上限（token）
            <input
              required
              type="number"
              min={16}
              max={65536}
              value={draft.output}
              onChange={(e) => edit({ output: Number(e.target.value) })}
            />
          </label>
          <label>
            超时（秒）
            <input
              required
              type="number"
              min={2}
              max={240}
              value={draft.timeout}
              onChange={(e) => edit({ timeout: Number(e.target.value) })}
            />
          </label>
          {draft.protocol === 'chat' && (
            <label>
              输出参数
              <select
                value={draft.modernLimit ? 'modern' : 'classic'}
                onChange={(e) => edit({ modernLimit: e.target.value === 'modern' })}
              >
                <option value="classic">max_tokens</option>
                <option value="modern">max_completion_tokens</option>
              </select>
            </label>
          )}
        </div>
        <div className="ai-line">
          <label className="ai-check">
            <input
              type="checkbox"
              checked={draft.stream}
              onChange={(e) => edit({ stream: e.target.checked })}
            />
            流式回答
          </label>
          {draft.protocol === 'chat' && draft.stream && (
            <label className="ai-check">
              <input
                type="checkbox"
                checked={draft.streamUsage}
                onChange={(e) => edit({ streamUsage: e.target.checked })}
              />
              请求流式用量
            </label>
          )}
          <label className="ai-check">
            <input
              type="checkbox"
              checked={draft.noStore}
              onChange={(e) => edit({ noStore: e.target.checked })}
            />
            发送 store=false
          </label>
        </div>
        <small>
          只开启服务商支持的参数。保留策略以服务商为准。更改地址、协议、服务商或模型 ID 后需重新授权。
        </small>
        <div className="ai-line">
          <label className="ai-check">
            <input
              type="checkbox"
              checked={draft.enabled}
              onChange={(e) =>
                edit({ enabled: e.target.checked, default: e.target.checked && draft.default })
              }
            />
            启用模型
          </label>
          <label className="ai-check">
            <input
              type="checkbox"
              disabled={!draft.enabled}
              checked={draft.default}
              onChange={(e) => edit({ default: e.target.checked })}
            />
            默认模型
          </label>
          <button type="submit" className="primary" disabled={busy || !changed}>
            保存模型
          </button>
        </div>
      </form>
      <div className="ai-line">
        <button disabled={busy || !saved.id || changed || !saved.ready} onClick={() => void probe('probe')}>
          <Plug size={15} />
          测试连接
        </button>
        <button
          disabled={busy || !saved.id || changed || !saved.ready}
          onClick={() => void probe('quality')}
        >
          验证五步讲题
        </button>
        {busy && <small>处理中…</small>}
      </div>
      <details>
        <summary>查看固定测试材料</summary>
        <p>仅在点击并确认后才调用当前服务。测试会计入全站额度，不发送成员数据。</p>
        <pre>{data.probe}</pre>
        <pre>{data.quality}</pre>
      </details>
      {hint && <small role="status">{hint}</small>}
      <Issue message={error} />
      {test && (
        <div className="ai-note">
          <strong>
            <CircleCheck size={15} /> {test.estimated ? '估算' : '实计'} {test.tokens} token
          </strong>
          {test.steps !== null && (
            <>
              <p>识别到 {test.steps} / 5 个步骤。这里只检查文字和差异特征，请另行核对推导和教学质量。</p>
              <ul>
                {test.checks.map((c) => (
                  <li key={c.label}>
                    {c.found ? '已识别' : '待核对'} · {c.label}
                  </li>
                ))}
              </ul>
            </>
          )}
          <pre>{test.answer}</pre>
        </div>
      )}
    </div>
  )
}

function GrantForm({
  account,
  models,
  onSaved,
}: {
  account: Account
  models: ModelConfig[]
  onSaved: (state: string) => void
}) {
  const [selected, setSelected] = useState(account.models)
  const [caps, setCaps] = useState(account.limits)
  const [active, setActive] = useState(account.enabled)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  async function save() {
    setBusy(true)
    setError('')
    try {
      await post('/tutor/admin/grant', { ...caps, user: account.id, models: selected, enabled: active })
      onSaved('已保存 ' + account.username + ' 的模型授权与个人额度。')
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }
  return (
    <form
      className="ai-form"
      onSubmit={(e) => {
        e.preventDefault()
        void save()
      }}
    >
      <div className="ai-between">
        <label className="ai-check">
          <input
            role="switch"
            type="checkbox"
            disabled={!account.active}
            checked={active && account.active}
            onChange={(e) => setActive(e.target.checked)}
          />
          {account.active ? '允许使用 AI 老师' : '账号已停用'}
        </label>
        <small>
          今日 {account.used.daily_requests} 次 · 本月 {account.used.monthly_tokens.toLocaleString()} token
        </small>
      </div>
      {models.length === 0 && <p className="muted">配置模型后可选择成员可用的范围。</p>}
      {models.map((row) => (
        <label key={row.id} className="ai-check">
          <input
            type="checkbox"
            checked={selected.includes(row.id)}
            onChange={() => setSelected(toggle(selected, row.id))}
          />
          {row.provider} · {row.name} · {row.protocol}
          {!row.enabled ? '（已停用）' : ''}
        </label>
      ))}
      <Limits value={caps} onChange={setCaps} />
      <Issue message={error} />
      <div className="ai-line">
        <button className="primary" type="submit" disabled={busy || !account.active}>
          保存成员设置
        </button>
      </div>
    </form>
  )
}

export function AIAdmin() {
  const [data, setData] = useState<AdminOverview>()
  const [caps, setCaps] = useState<Forecast>()
  const [account, setAccount] = useState(0)
  const [reload, setReload] = useState(0)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    let ignore = false
    api<AdminOverview>('/tutor/admin')
      .then((d) => {
        if (!ignore) {
          setData(d)
          setCaps(d.site)
          setError('')
        }
      })
      .catch((e) => {
        if (!ignore) setError(message(e))
      })
    return () => {
      ignore = true
    }
  }, [reload])
  function saved(note: string) {
    setNotice(note)
    setReload((n) => n + 1)
  }
  async function saveSite() {
    setBusy(true)
    setError('')
    try {
      await post('/tutor/admin/site', caps)
      saved('全站共享预算已更新。')
    } catch (e) {
      setError(message(e))
    } finally {
      setBusy(false)
    }
  }
  const current = data?.accounts.find((row) => row.id === account) || data?.accounts[0]
  return (
    <section className="cb-ai ai-page" aria-label="AI 管理">
      <div className="ai-between">
        <div>
          <h2>AI 老师与额度</h2>
          <p className="muted">先绑定服务和模型，再为成员单独授权。新账号默认关闭。</p>
        </div>
        <button aria-label="刷新用量" onClick={() => saved('')}>
          <RefreshCw size={15} />
          刷新
        </button>
      </div>
      <Issue message={error} />
      {notice && (
        <div className="ai-note" role="status">
          {notice}
        </div>
      )}
      {data && caps && (
        <>
          <div className="ai-admin-grid">
            <ModelForm data={data} onSaved={saved} />
            <div className="ai-form">
              <div className="ai-form card">
                <h3>成员授权</h3>
                {current && (
                  <>
                    <select
                      aria-label="选择成员"
                      value={current.id}
                      onChange={(e) => setAccount(Number(e.target.value))}
                    >
                      {data.accounts.map((entry) => (
                        <option key={entry.id} value={entry.id}>
                          {entry.username} · {entry.enabled ? '已授权' : '未授权'}
                        </option>
                      ))}
                    </select>
                    <GrantForm
                      key={current.id + ':' + reload}
                      account={current}
                      models={data.models}
                      onSaved={saved}
                    />
                  </>
                )}
              </div>
              <form
                className="ai-form card"
                onSubmit={(event) => {
                  event.preventDefault()
                  void saveSite()
                }}
              >
                <h3>全站预算</h3>
                <small>
                  今日已发 {data.used.daily_requests} 次 · 当前并发 {data.used.concurrent}
                </small>
                <Limits value={caps} onChange={setCaps} />
                <div>
                  <button type="submit" disabled={busy}>
                    保存全站设置
                  </button>
                </div>
              </form>
            </div>
          </div>
          <section className="ai-form card">
            <h3>本月用量</h3>
            <p className="muted">
              共 {data.used.monthly_requests} 次请求，{data.used.failed} 次未完成。已计{' '}
              {data.used.monthly_tokens.toLocaleString()} token，其中 {data.used.estimated} 次按估算结算。
            </p>
            {data.breakdown.length > 0 && (
              <div className="ai-table">
                <table>
                  <thead>
                    <tr>
                      {['成员', '模型', '用途', '请求', '未完成占比', 'token', '估算次数'].map((title) => (
                        <th key={title}>{title}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {data.breakdown.map((row, index) => (
                      <tr key={index}>
                        <td>{data.accounts.find((a) => a.id === row.user_id)?.username}</td>
                        <td>
                          {row.provider} · {row.name}
                        </td>
                        <td>
                          {row.purpose === 'teach'
                            ? '讲题'
                            : row.purpose === 'probe'
                              ? '测试连接'
                              : '五步核验'}
                        </td>
                        <td>{row.requests}</td>
                        <td>{((row.failures * 100) / row.requests).toFixed(1)}%</td>
                        <td>{row.tokenCount.toLocaleString()}</td>
                        <td>{row.estimates}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </>
      )}
    </section>
  )
}
