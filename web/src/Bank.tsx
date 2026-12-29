import { useEffect, useRef, useState, type FormEvent } from 'react'
import { ArrowRight, ChevronRight, FilePlus2, ImagePlus, Link2, Plus, Trash2, Upload } from 'lucide-react'
import { api, post } from './api'
import { problemInput, problemUrl } from './original'
import {
  Badge,
  Banner,
  Empty,
  External,
  fail,
  flash,
  Heading,
  Load,
  Markdown,
  Modal,
  msg,
  Query,
  readBase64,
  study,
  Toggle,
  useData,
  work,
} from './ui'
import { beginCheck, lessonName, newDraft, useSite } from './site'
import type { Bank, ProblemMeta, Statement } from './types'
import { emptyBankView, matchesProblem, practiceLabels, practiceProgress, type BankView } from './practice'
import './bank.css'

type Source = 'local' | 'external' | 'private'
export const platform: Record<string, string> = {
  local: '站内练习',
  cf: 'Codeforces',
  luogu: '洛谷',
  oj7: '柒行 OJ',
  private: '私有题目',
  blank: '空白草稿',
  lab: '对拍实验',
}
const blank: Statement = { statement: '', input: '', output: '', constraints: '', samples: [] }
type Edit = ProblemMeta & {
  original: string
  content: Statement
  versions: { version: number; created_at: string }[]
}
const labels = { statement: '题目描述', input: '输入格式', output: '输出格式', constraints: '数据范围' }

export function StatementEditor({
  id,
  close,
  saved,
}: {
  id: string
  close: () => void
  saved: () => void
}) {
  const { catalog } = useSite()
  const [page, setPage] = useState<'raw' | 'parts' | 'preview'>('raw')
  const [doc, setDoc] = useState<Edit>(),
    [err, issue] = useState('')
  const [saving, busy] = useState(false),
    [unmatched, warning] = useState(false)
  async function load(version?: string) {
    const result = await api<Edit>(
      '/problems/statement?ref=' + encodeURIComponent(id) + (version ? '&version=' + version : ''),
    )
    setDoc({ ...result, content: { ...blank, ...result.content } })
    setPage(result.revision ? 'parts' : 'raw')
  }
  useEffect(() => {
    load().catch((e) => issue(msg(e)))
  }, [id])
  if (!doc)
    return (
      <Modal title="读取题面" onClose={close}>
        <Load error={err} />
      </Modal>
    )
  const state = doc,
    content = doc.content
  const modify = (part: Partial<Statement>) => setDoc({ ...state, content: { ...content, ...part } })
  const field = (k: keyof typeof labels) => (
    <label key={k}>
      {labels[k]}
      <textarea
        rows={k === 'statement' ? 5 : 2}
        value={content[k]}
        onChange={(e) => modify({ [k]: e.target.value })}
      />
    </label>
  )
  async function preview() {
    const res = await post<{ title: string; content: Statement; unpaired: boolean }>('/problems/preview', {
      raw: state.original,
    })
    setDoc({ ...state, content: res.content, title: res.title || state.title })
    warning(res.unpaired)
    setPage('parts')
  }
  async function put() {
    busy(true)
    try {
      await post('/problems/statement', {
        ref: id,
        revision: state.revision,
        original: state.original,
        content,
        title: state.title,
        skills: state.skills,
      })
      flash('私有题面已保存')
      saved()
    } catch (e) {
      issue(msg(e))
    } finally {
      busy(false)
    }
  }
  async function image(file: File) {
    if (file.size > 2200000) throw new Error('请使用小于 2.2 MB 的静态图片。')
    const res = await post<{ url: string }>('/images', { image: await readBase64(file) })
    modify({ statement: content.statement + '\n\n![个人插图](' + res.url + ')' })
  }
  return (
    <Modal title="私有题面" onClose={close} wide>
      <div className="stack">
        <div className="between wrap">
          <div className="segments">
            {(['raw', 'parts', 'preview'] as const).map((mode, i) => (
              <button key={mode} className={page === mode ? 'active' : ''} onClick={() => setPage(mode)}>
                {['原文', '编辑分区', '保存预览'][i]}
              </button>
            ))}
          </div>
          {!!doc.versions.length && (
            <label className="toggle">
              历史版本
              <select
                value=""
                onChange={(e) => {
                  if (e.target.value) load(e.target.value).catch((e) => issue(msg(e)))
                }}
              >
                <option value="">载入对照</option>
                {doc.versions.map((x) => (
                  <option key={x.version} value={x.version}>
                    v{x.version} · {x.created_at.slice(0, 10)}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
        {err && <Banner>{err}</Banner>}
        {page === 'raw' ? (
          <>
            <label>
              粘贴本人有权使用的题面
              <textarea
                rows={12}
                value={doc.original}
                maxLength={300000}
                placeholder={'# 标题\n## 题目描述\n…\n## 样例输入 1\n…\n## 样例输出 1\n…'}
                onChange={(e) => setDoc({ ...doc, original: e.target.value })}
              />
            </label>
            <div className="row wrap">
              <label className="button">
                <Upload />
                读取文件
                <input
                  hidden
                  type="file"
                  accept=".md,.txt,.markdown"
                  onChange={(e) => {
                    const file = e.target.files?.[0]
                    if (!file) return
                    if (file.size > 1000000) {
                      issue('文件过大')
                      return
                    }
                    file
                      .text()
                      .then((original) => setDoc({ ...doc, original }))
                      .catch(fail)
                  }}
                />
              </label>
              <button
                onClick={() => {
                  modify({ statement: doc.original })
                  setPage('parts')
                }}
              >
                全文作为描述
              </button>
              <button className="primary push" onClick={() => preview().catch((e) => issue(msg(e)))}>
                识别分区与样例
                <ArrowRight />
              </button>
            </div>
          </>
        ) : page === 'parts' ? (
          <>
            <label>
              标题
              <input
                maxLength={180}
                value={doc.title}
                onChange={(e) => setDoc({ ...doc, title: e.target.value })}
              />
            </label>
            {field('statement')}
            <div className="row wrap">
              <label className="button">
                <ImagePlus />
                添加插图
                <input
                  hidden
                  type="file"
                  accept="image/png,image/jpeg,image/webp"
                  onChange={(e) => {
                    const f = e.target.files?.[0]
                    if (f) image(f).catch((e) => issue(msg(e)))
                  }}
                />
              </label>
              <small className="muted">支持 Markdown、表格与 $公式$。图片只对本人可见。</small>
            </div>
            <div className="form-grid">
              {field('input')}
              {field('output')}
            </div>
            {field('constraints')}
            <details>
              <summary>
                关联技能 · {doc.skills.map((k) => lessonName(catalog, k)).join('、') || '未设置'}
              </summary>
              <div className="row wrap">
                {catalog.lessons.map((l) => (
                  <button
                    key={l.id}
                    className="small"
                    aria-pressed={doc.skills.includes(l.id)}
                    onClick={() =>
                      setDoc({
                        ...doc,
                        skills: doc.skills.includes(l.id)
                          ? doc.skills.filter((k) => k !== l.id)
                          : [...doc.skills, l.id],
                      })
                    }
                  >
                    {l.title}
                  </button>
                ))}
              </div>
            </details>
            <div className="between">
              <h3>样例配对</h3>
              <button
                onClick={() =>
                  modify({
                    samples: [
                      ...content.samples,
                      { name: '样例 ' + (content.samples.length + 1), input: '', expected: null },
                    ],
                  })
                }
              >
                <Plus />
                添加样例
              </button>
            </div>
            {unmatched && <Banner>检测到未配对的输入或输出。请核对后再确认。</Banner>}
            {content.samples.map((sample, i) => {
              const change = (fields: Partial<typeof sample>) =>
                modify({ samples: content.samples.map((s, j) => (j === i ? { ...s, ...fields } : s)) })
              return (
                <div className="stack tight divide" key={i}>
                  <div className="row wrap">
                    <input
                      aria-label="样例名"
                      value={sample.name}
                      onChange={(e) => change({ name: e.target.value })}
                    />
                    <Toggle
                      label="有预期输出"
                      value={sample.expected != null}
                      onChange={(v) => change({ expected: v ? '' : null })}
                    />
                    <select
                      className="push"
                      aria-label="交换预期输出"
                      value=""
                      onChange={(e) => {
                        const idx = Number(e.target.value)
                        const list = content.samples.map((s) => ({ ...s }))
                        ;[list[idx].expected, list[i].expected] = [sample.expected, list[idx].expected]
                        modify({ samples: list })
                      }}
                    >
                      <option value="" disabled>
                        交换预期输出
                      </option>
                      {content.samples.map((other, j) => (
                        <option value={j} key={j}>
                          {other.name}
                        </option>
                      ))}
                    </select>
                    <button
                      className="icon negative"
                      aria-label="删除样例"
                      onClick={() => modify({ samples: content.samples.filter((_, j) => j !== i) })}
                    >
                      <Trash2 />
                    </button>
                  </div>
                  <div className="form-grid">
                    <textarea
                      aria-label="样例输入"
                      rows={3}
                      value={sample.input}
                      onChange={(e) => change({ input: e.target.value })}
                    />
                    <textarea
                      aria-label="样例输出"
                      rows={3}
                      disabled={sample.expected == null}
                      value={sample.expected ?? ''}
                      onChange={(e) => change({ expected: e.target.value })}
                    />
                  </div>
                </div>
              )
            })}
            <button className="primary" onClick={() => setPage('preview')}>
              预览编辑结果
            </button>
          </>
        ) : (
          <>
            <h2>{doc.title}</h2>
            {(Object.keys(labels) as (keyof typeof labels)[]).map((key) =>
              content[key] ? (
                <section key={key}>
                  <h3>{labels[key]}</h3>
                  <Markdown text={content[key]} />
                </section>
              ) : null,
            )}
            {content.samples.map((s, i) => (
              <section className="stack tight" key={i}>
                <h4>{s.name}</h4>
                <div className="form-grid">
                  <pre className="codebox">{s.input}</pre>
                  <pre className="codebox">{s.expected ?? '无预期输出'}</pre>
                </div>
              </section>
            ))}
            <div className="between">
              <button onClick={() => setPage('parts')}>返回编辑</button>
              <button
                className="primary"
                disabled={saving || !doc.title.trim() || (!content.statement && !content.samples.length)}
                onClick={put}
              >
                确认保存为私有版本
              </button>
            </div>
          </>
        )}
      </div>
    </Modal>
  )
}

async function openOriginal(value: string) {
  const row = await post<ProblemMeta>('/problems/create', { rawId: problemInput(value) })
  work(row.id)
}

function OriginalEntry() {
  const [value, setValue] = useState('')
  const [error, setError] = useState('')
  const [opening, setOpening] = useState(false)
  async function open(e: FormEvent) {
    e.preventDefault()
    if (opening) return
    setOpening(true)
    setError('')
    try {
      await openOriginal(value)
    } catch (e) {
      setError(msg(e))
    } finally {
      setOpening(false)
    }
  }
  return (
    <form className="card original-entry" onSubmit={open}>
      <label htmlFor="oj-problem">
        <Link2 />
        从原站做题
      </label>
      <input
        id="oj-problem"
        aria-label="OJ 题号或链接"
        placeholder="P8218、CF 474B 或原题链接"
        autoComplete="off"
        spellCheck={false}
        maxLength={2048}
        required
        value={value}
        disabled={opening}
        onChange={(e) => {
          setValue(e.target.value)
          setError('')
        }}
      />
      <button className="primary" disabled={opening}>
        进入工作台 <ArrowRight />
      </button>
      {error && <Banner>{error}</Banner>}
    </form>
  )
}

export function NewProblem({ close }: { close: () => void }) {
  const [tab, pick] = useState('link'),
    [rawId, type] = useState(''),
    [domain, setDomain] = useState(''),
    [pid, setPid] = useState(''),
    [title, name] = useState('')
  const [info, show] = useState<ProblemMeta>(),
    [err, issue] = useState(''),
    [owner, setOwner] = useState('')
  const request = useRef(0)
  useEffect(
    () => () => {
      request.current++
    },
    [],
  )
  const clear = () => {
    request.current++
    show(undefined)
    issue('')
  }
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    const current = ++request.current
    try {
      const inputs =
        tab === 'link' ? { rawId: problemInput(rawId) } : tab === 'school' ? { domain, pid } : {}
      if (tab !== 'private' && !info) {
        const preview = await post<ProblemMeta>('/problems/preview', inputs)
        if (current === request.current) show(preview)
        return
      }
      const result = await post<ProblemMeta>('/problems/create', {
        mode: tab,
        ...inputs,
        title: tab === 'link' ? undefined : title,
      })
      if (current !== request.current) return
      if (tab === 'private') setOwner(result.id)
      else {
        close()
        work(result.id)
      }
    } catch (e) {
      if (current === request.current) issue(msg(e))
    }
  }
  if (owner)
    return (
      <StatementEditor
        id={owner}
        close={close}
        saved={() => {
          close()
          work(owner)
        }}
      />
    )
  return (
    <Modal title="添加题目" onClose={close}>
      <form className="stack" onSubmit={submit}>
        <div className="segments">
          {[
            ['link', '题号或链接'],
            ['school', '校 OJ 手填'],
            ['private', '私有导入'],
          ].map(([k, t]) => (
            <button
              type="button"
              key={k}
              className={tab === k ? 'active' : ''}
              onClick={() => {
                clear()
                pick(k)
              }}
            >
              {t}
            </button>
          ))}
        </div>
        {tab === 'link' && (
          <label>
            原站题号或 HTTPS 链接
            <input
              value={rawId}
              onChange={(e) => {
                clear()
                type(e.target.value)
              }}
              placeholder="P8218、CF 474B、oj7.cn/d/…/p/…"
              autoComplete="off"
              spellCheck={false}
              maxLength={2048}
              autoFocus
              required
            />
          </label>
        )}
        {tab === 'school' && (
          <div className="form-grid">
            <label>
              域 ID（默认域留空）
              <input
                value={domain}
                onChange={(e) => {
                  clear()
                  setDomain(e.target.value)
                }}
              />
            </label>
            <label>
              题号
              <input
                value={pid}
                onChange={(e) => {
                  clear()
                  setPid(e.target.value)
                }}
                required
              />
            </label>
          </div>
        )}
        {tab !== 'link' && (
          <label>
            自定义标题
            <input
              value={title}
              maxLength={180}
              onChange={(e) => name(e.target.value)}
              placeholder="可选"
            />
          </label>
        )}
        {info && (
          <div className="stack tight">
            <strong>
              {platform[info.platform]} · {info.id} {info.title !== info.id && info.title}
            </strong>
            {problemUrl(info) && <External url={info.url}>独立打开原题核对</External>}
          </div>
        )}
        {err && <Banner>{err}</Banner>}
        <p className="muted small">
          {tab === 'private'
            ? '接下来可以粘贴你有权使用的题面，保存后只有你能看到。'
            : '同一道题会回到原来的草稿。进入工作台后可直接看原站网页，无需导入题面。'}
        </p>
        <button className="primary">
          {tab === 'private' ? '进入题面导入' : info ? '确认打开' : '核对题目'}
          <ArrowRight />
        </button>
      </form>
    </Modal>
  )
}

const sources: Record<Source, string> = { external: '原站选题', private: '我的题目', local: '站内练习' }

export function BankPage({ query }: { query?: string }) {
  const { catalog, dashboard, bankView } = useSite()
  const { data, error, refresh } = useData<Bank>('/problems')
  const [view, setView] = useState<BankView>(() =>
    query ? { ...emptyBankView, skill: query, source: 'local' } : (bankView.current ?? emptyBankView),
  )
  const { source, query: q, skill, platform: filter, progress, kind, tags } = view
  const [show, toggle] = useState(false)
  const [open, detail] = useState<ProblemMeta>()
  const focus = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (data && focus.current) {
      focus.current.scrollIntoView({ block: 'center' })
      focus.current.focus({ preventScroll: true })
    }
  }, [data])
  if (!data || !dashboard) return <Load error={error} retry={refresh} />
  const update = (change: Partial<BankView>) => {
    const next = { ...view, focus: undefined, ...change }
    if (!query) bankView.current = next
    setView(next)
  }
  function remember(id: string) {
    if (!query) bankView.current = { ...view, focus: id }
  }
  const history = new Map(dashboard.records.map((a) => [a.ref, a]))
  const seen = new Set(dashboard.seen)
  const due = new Set(dashboard.reviews.filter((s) => s.ready).map((s) => s.ref))
  const status = (id: string) => practiceProgress(history.get(id), seen.has(id))
  const own = new Map(data.private.map((p) => [p.id, p]))
  const suggested = new Map(data.external.map((p) => [p.id, p]))
  // Combine this account's links with the course suggestions for display only.
  const originals = [
    ...data.private.filter(problemUrl).map((p) => ({ ...suggested.get(p.id), ...p })),
    ...data.external.filter((p) => !own.has(p.id)),
  ]
  const groups = { ...data, external: originals }
  const matching = (key: Source) =>
    groups[key].filter(
      (t) =>
        (!skill || t.skills.includes(skill)) &&
        matchesProblem(t, q, (k) => lessonName(catalog, k)) &&
        (key === 'local'
          ? (!kind || t.kind === kind) &&
            (!progress || (progress === 'due' ? due.has(t.id) : status(t.id) === progress))
          : !filter || filter === t.platform),
    )
  const items = matching(source)
  const changed = !!(q || skill || filter || kind || progress)
  const others = (Object.keys(sources) as Source[]).filter((k) => k !== source)
  return (
    <>
      <Heading title="题库" sub="支持洛谷、Codeforces 和柒行 OJ。题目不在下方列表里也能做，无需导入题面。">
        <button onClick={() => newDraft().catch(fail)}>
          <FilePlus2 />
          空白草稿
        </button>
        <button onClick={() => toggle(true)}>
          <Plus />
          添加题目
        </button>
      </Heading>
      <OriginalEntry />
      <div className="card bank-card stack">
        <div className="bar-tabs">
          {(Object.keys(sources) as Source[]).map((key) => (
            <button
              key={key}
              className={source === key ? 'active' : ''}
              aria-pressed={source === key}
              onClick={() => update({ source: key, platform: '', progress: '', kind: '' })}
            >
              {sources[key]} <Badge>{matching(key).length}</Badge>
            </button>
          ))}
        </div>
        <div className="row wrap bank-filters">
          <div className="grow">
            <Query
              placeholder="在列表中搜索题号、标题或知识点"
              value={q}
              onChange={(query) => update({ query })}
            />
          </div>
          {source !== 'local' && (
            <select aria-label="平台" value={filter} onChange={(e) => update({ platform: e.target.value })}>
              <option value="">全部平台</option>
              {Object.entries(platform)
                .filter(([k]) => groups[source].some((item) => item.platform === k))
                .map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
            </select>
          )}
          <select aria-label="专题筛选" value={skill} onChange={(e) => update({ skill: e.target.value })}>
            <option value="">全部知识点</option>
            {catalog.lessons.map((l) => (
              <option key={l.id} value={l.id}>
                {l.title}
              </option>
            ))}
          </select>
          {source === 'local' && (
            <>
              <select aria-label="题目类型" value={kind} onChange={(e) => update({ kind: e.target.value })}>
                <option value="">全部题型</option>
                <option value="quiz">推演题</option>
                <option value="code">编程题</option>
              </select>
              <select
                aria-label="练习进度"
                value={progress}
                onChange={(e) => update({ progress: e.target.value })}
              >
                <option value="">全部进度</option>
                {Object.entries(practiceLabels).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
                <option value="due">到期复习</option>
              </select>
            </>
          )}
          <Toggle label="显示标签" value={tags} onChange={(tags) => update({ tags })} />
        </div>
        {changed && (
          <div className="row wrap search-summary">
            <span role="status">
              {items.length ? '找到 ' + items.length + ' 道题' : '这个分类里没找到'}
            </span>
            {q &&
              others.map(
                (k) =>
                  matching(k).length > 0 && (
                    <button
                      key={k}
                      className="link"
                      onClick={() => update({ source: k, platform: '', progress: '', kind: '' })}
                    >
                      去{sources[k]}看 {matching(k).length} 道
                    </button>
                  ),
              )}
            <button className="link push" onClick={() => update({ ...emptyBankView, source, tags })}>
              清除筛选
            </button>
          </div>
        )}
        <div className="scroll-x" hidden={!items.length}>
          <table className="bank-table">
            <thead>
              <tr>
                <th>题目</th>
                <th>{source === 'local' ? '类型' : '平台'}</th>
                <th>{source === 'local' ? '预计时间' : '原站难度'}</th>
                <th>{source === 'local' ? '进度' : '题面'}</th>
                <th>开始练习</th>
              </tr>
            </thead>
            <tbody>
              {items.map((t) => {
                const practice = status(t.id)
                return (
                  <tr key={t.id} onClickCapture={() => remember(t.id)}>
                    <td>
                      <button
                        ref={view.focus === t.id ? focus : undefined}
                        className="text"
                        onClick={() => detail(t)}
                      >
                        {t.url && t.title !== t.id && <span className="mono">{t.id}</span>}{' '}
                        <strong>{t.title}</strong>
                      </button>
                      {tags && (
                        <div className="row wrap tight">
                          {t.skills.map((k) => (
                            <button key={k} onClick={() => study(k)} className="link small">
                              {lessonName(catalog, k)}
                            </button>
                          ))}
                        </div>
                      )}
                    </td>
                    <td>
                      {source === 'local' ? (t.kind === 'quiz' ? '推演' : '编程') : platform[t.platform]}
                    </td>
                    <td>{source === 'local' ? t.minutes + ' 分钟' : t.difficulty || '未知'}</td>
                    <td>
                      {source === 'local' ? (
                        <span className="row tight wrap">
                          <Badge
                            tone={practice === 'independent' ? 'ok' : practice === 'fresh' ? '' : 'info'}
                          >
                            {practiceLabels[practice]}
                          </Badge>
                          {due.has(t.id) && <Badge tone="warn">到期复习</Badge>}
                        </span>
                      ) : (
                        <Badge>{t.revision ? '已载入' : t.url ? '原站查看' : t.status}</Badge>
                      )}
                    </td>
                    <td>
                      <div className="row tight">
                        {problemUrl(t) && <External url={t.url}>原题</External>}
                        {source === 'local' && due.has(t.id) && (
                          <button className="small" onClick={() => beginCheck(t.id).catch(fail)}>
                            无提示重做
                          </button>
                        )}
                        {t.independent && !seen.has(t.id) && (
                          <button className="small" onClick={() => beginCheck(t.id).catch(fail)}>
                            独立检测
                          </button>
                        )}
                        <button className="small" onClick={() => work(t.id)}>
                          {source === 'local' && practice === 'unfinished' ? '继续练习' : '练习'}
                          <ChevronRight />
                        </button>
                      </div>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
        {!items.length && (
          <Empty>
            {q.trim() ? (
              <>
                如果输入的是原站题号或链接，可以直接打开。
                <button onClick={() => openOriginal(q).catch(fail)}>用此题号或链接练习</button>
              </>
            ) : source === 'private' && !changed ? (
              <>打开过的原题、空白草稿和私有题目会出现在这里。</>
            ) : (
              '换个关键词，或减少几个筛选条件试试。'
            )}
          </Empty>
        )}
      </div>
      {open && (
        <Modal title={open.title} onClose={() => detail(undefined)}>
          <div className="stack">
            <div className="row">
              <Badge>{platform[open.platform]}</Badge>
              {open.minutes && <span>{open.minutes} 分钟</span>}
            </div>
            {open.reason && (
              <>
                <p>{open.reason}</p>
                <p className="muted">
                  {open.difficulty} · {open.difficultySource}
                </p>
              </>
            )}
            <details>
              <summary>关联技能与先修</summary>
              {open.skills.map((k) => (
                <div key={k} className="row wrap">
                  <button className="link" onClick={() => study(k)}>
                    {lessonName(catalog, k)}
                  </button>
                  {catalog.lessons
                    .find((l) => l.id === k)
                    ?.prerequisites.map((p) => (
                      <button key={p} className="small" onClick={() => study(p)}>
                        {lessonName(catalog, p)}
                      </button>
                    ))}
                </div>
              ))}
            </details>
            <div className="row wrap">
              {problemUrl(open) && <External url={open.url}>打开原题</External>}
              <button className="primary" onClick={() => work(open.id)}>
                前往工作台
              </button>
            </div>
          </div>
        </Modal>
      )}
      {show && (
        <NewProblem
          close={() => {
            toggle(false)
            refresh()
          }}
        />
      )}
    </>
  )
}
