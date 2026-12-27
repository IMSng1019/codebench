import { useRef, useState } from 'react'
import { CheckCircle2, Download, FileCheck2, FileUp, ShieldCheck } from 'lucide-react'
import { api, csrf, getActor } from './api'
import { useSite } from './site'
import { Banner, dateTime, msg, saveBlob } from './ui'

type Summary = { title: string; inserted: number; kept: number; conflicts: number }
type Report = {
  created: string
  sections: Record<string, Summary>
  messages: string[]
  inserted: number
  kept: number
  conflicts: number
  preview: boolean
  ticket?: string
}

async function exportFile(chats: boolean, memories: boolean) {
  const headers = new Headers({ 'Content-Type': 'application/json', 'X-CSRFToken': csrf() })
  const actor = getActor()
  if (actor) headers.set('X-CodeBench-Actor', String(actor))
  const result = await fetch('/api/archive/export', {
    method: 'POST',
    credentials: 'same-origin',
    cache: 'no-store',
    redirect: 'error',
    headers,
    body: JSON.stringify({ chats, memories }),
  })
  if (!result.ok || !result.headers.get('Content-Disposition')?.startsWith('attachment')) {
    const reason = await result.json().catch(() => null)
    if (result.status === 401) window.dispatchEvent(new Event('cb:expired'))
    throw new Error(reason?.error || '未能生成归档文件，请稍后重试。')
  }
  const name = 'CodeBench-' + new Date().toISOString().slice(0, 10) + '.json'
  saveBlob(await result.blob(), name)
}

function Preview({ report }: { report: Report }) {
  const sections = Object.entries(report.sections).filter(
    ([, row]) => row.inserted || row.kept || row.conflicts,
  )
  return (
    <section className="stack" aria-label="归档结果">
      <div className="between wrap">
        <h3 className="row tight">
          {report.preview ? <FileCheck2 /> : <CheckCircle2 />}
          {report.preview ? '合并预览' : '已合并'}
        </h3>
        <span className="muted small">导出于 {dateTime(report.created)}</span>
      </div>
      <div className="row wrap">
        <span className="badge ok">
          {report.preview ? '将新增' : '新增'} {report.inserted} 条
        </span>
        <span className="badge">相同记录 {report.kept} 条</span>
        <span className="badge warn">冲突 {report.conflicts} 处</span>
      </div>
      {sections.length > 0 && (
        <div style={{ overflowX: 'auto' }}>
          <table>
            <thead>
              <tr>
                <th>内容</th>
                <th>新增</th>
                <th>相同</th>
                <th>冲突</th>
              </tr>
            </thead>
            <tbody>
              {sections.map(([key, row]) => (
                <tr key={key}>
                  <td>{row.title}</td>
                  <td>{row.inserted}</td>
                  <td>{row.kept}</td>
                  <td>{row.conflicts}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {report.messages.length > 0 && (
        <details open>
          <summary>冲突处理（最多列出前 100 项）</summary>
          <ul style={{ maxHeight: '14rem', overflowY: 'auto', overflowWrap: 'anywhere' }}>
            {report.messages.map((text, i) => (
              <li key={i}>{text}</li>
            ))}
          </ul>
        </details>
      )}
    </section>
  )
}

export function Archive() {
  const { reload, preferences } = useSite()
  const [chats, setChats] = useState(false)
  const [memories, setMemories] = useState(false)
  const [restore, setRestore] = useState(false)
  const [file, setFile] = useState<File>()
  const [report, setReport] = useState<Report>()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState<'export' | 'preview' | 'merge' | ''>('')
  const [notice, setNotice] = useState('')
  const input = useRef<HTMLInputElement>(null)

  function select(next?: File) {
    setError('')
    setReport(undefined)
    setFile(undefined)
    setNotice('')
    if (!next) return
    if (!next.size || next.size > 128 * 1024 * 1024) {
      setError('请选择大小不超过 128 MiB 的完整 JSON 归档。')
      return
    }
    setFile(next)
  }
  async function download() {
    if (busy) return
    setBusy('export')
    setError('')
    setNotice('')
    try {
      await exportFile(chats, memories)
      setNotice('已开始下载。文件含私人学习资料，请妥善保管。')
    } catch (e) {
      setError(msg(e))
    } finally {
      setBusy('')
    }
  }
  async function upload(action: 'preview' | 'merge') {
    if (!file || busy) return
    const headers = new Headers({ 'Content-Type': 'application/octet-stream' })
    if (action === 'merge') {
      if (!report?.ticket || !report.preview) return
      headers.set('X-CodeBench-Preview', report.ticket)
    }
    setBusy(action)
    setError('')
    setNotice('')
    try {
      const path = '/archive/import?action=' + action + '&settings=' + (restore ? 'restore' : 'keep')
      const data = await api<Report>(path, { method: 'POST', headers, body: file })
      setReport(data)
      if (!data.preview) {
        setFile(undefined)
        if (input.current) input.current.value = ''
        reload()
        if (restore) await preferences({})
      }
    } catch (e) {
      setError(msg(e))
      setReport(undefined)
    } finally {
      setBusy('')
    }
  }
  return (
    <section className="stack" aria-label="个人数据归档">
      <div className="card stack">
        <h2 className="row">
          <Download />
          导出个人档案
        </h2>
        <p className="muted">
          包含学习进度、成长明细、计划、比赛复盘、笔记、模板、私人题面与插图、工作区各版本、测试用例和反例。登录凭据和服务器密钥不在导出范围内。
        </p>
        <div className="row wrap">
          <label className="toggle">
            <input
              type="checkbox"
              checked={chats}
              disabled={!!busy}
              onChange={(e) => setChats(e.target.checked)}
            />
            包含 AI 会话和草稿
          </label>
          <label className="toggle">
            <input
              type="checkbox"
              checked={memories}
              disabled={!!busy}
              onChange={(e) => setMemories(e.target.checked)}
            />
            包含长期记忆
          </label>
        </div>
        {memories && !chats && (
          <small className="muted">
            如需恢复来自会话的记忆，请同时保留来源会话。缺失来源时会跳过关联记忆。
          </small>
        )}
        <div className="row wrap">
          <button className="primary" disabled={!!busy} onClick={() => void download()}>
            <Download />
            {busy === 'export' ? '生成中…' : '下载 JSON 档案'}
          </button>
          <small className="muted">可直接阅读，签名仅校验完整性。文件没有加密。</small>
        </div>
        {notice && (
          <p role="status" className="accent">
            {notice}
          </p>
        )}
      </div>
      <div className="card stack">
        <h2 className="row">
          <FileUp />
          恢复与合并
        </h2>
        <p className="muted">
          仅接受本站为当前账号生成的原始文件。先预览冲突，再决定是否合并。保留现有记录，分叉的工作区会另存副本。导入的记忆默认暂停，旧对话只供回看。
        </p>
        <label>
          选择原始 JSON 文件（最多 128 MiB）
          <input
            ref={input}
            type="file"
            accept=".json,application/json"
            disabled={!!busy}
            onChange={(e) => select(e.target.files?.[0])}
          />
        </label>
        <label className="toggle">
          <input
            type="checkbox"
            checked={restore}
            disabled={!!busy}
            onChange={(e) => {
              setRestore(e.target.checked)
              setReport(undefined)
            }}
          />
          同时用档案中的显示、语言和路线偏好替换现有个人设置
        </label>
        <div className="row wrap">
          <button disabled={!file || !!busy} onClick={() => void upload('preview')}>
            <FileCheck2 />
            {busy === 'preview' ? '正在核验…' : '预览合并'}
          </button>
          {file && (
            <small className="muted">
              {(file.size / 1024 / 1024).toFixed(2)} MiB · 预览凭证 15 分钟内有效
            </small>
          )}
        </div>
        {report && <Preview report={report} />}
        {report?.preview && (
          <div className="row wrap">
            <button className="primary" disabled={!!busy} onClick={() => void upload('merge')}>
              <ShieldCheck />
              {busy === 'merge' ? '正在合并…' : '核对无误，确认合并'}
            </button>
            <button disabled={!!busy} onClick={() => setReport(undefined)}>
              取消
            </button>
          </div>
        )}
      </div>
      {error && <Banner>{error}</Banner>}
    </section>
  )
}
