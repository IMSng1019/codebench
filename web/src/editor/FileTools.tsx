import { useState, type ChangeEvent, type ReactNode } from 'react'
import { diffLines } from 'diff'
import {
  ChevronDown,
  ChevronRight,
  Download,
  FileCode,
  FilePlus,
  FolderPlus,
  History,
  MoreHorizontal,
  Plus,
  Search,
  Trash2,
  Upload,
} from 'lucide-react'
import { post } from '../api'
import {
  Badge,
  Banner,
  dateTime,
  download,
  Empty,
  fail,
  flash,
  Load,
  Modal,
  msg,
  Query,
  readBase64,
  Toggle,
  useData,
} from '../ui'
import type { ProgramProps } from './Program'
import { runLanguages, runRoles, type LangID, type Role, type RunTarget } from '../runs'
import type { Note, Project, Snapshot } from '../types'
import type { ProjectController } from './useProject'

export type ToolName =
  | 'new'
  | 'folder'
  | 'rename'
  | 'duplicate'
  | 'delete'
  | 'targets'
  | 'versions'
  | 'import'
  | 'templates'
  | 'conflict'
  | 'search'
export type FileTool = { type: ToolName; path?: string; content?: string; isDir?: boolean }
const titles: Record<ToolName, string> = {
  new: '新建文件',
  folder: '创建目录',
  rename: '重命名或移动',
  duplicate: '复制到工作区',
  delete: '移除文件或目录',
  targets: '运行目标与依赖',
  versions: '版本历史',
  import: '导入文件',
  templates: '个人模板与片段',
  conflict: '解决版本冲突',
  search: '在项目中查找',
}
function directories(s: Project) {
  const folders = new Set(s.folders)
  for (const name of [...Object.keys(s.files), ...s.folders]) {
    const all = name.split('/')
    for (let i = 1; i < all.length; i++) folders.add(all.slice(0, i).join('/'))
  }
  return [...folders]
}
export function Tree({
  controller: c,
  tool,
  canImport,
}: {
  controller: ProjectController
  tool: (t: FileTool) => void
  canImport: boolean
}) {
  const [menu, choose] = useState(''),
    [collapse, toggle] = useState<string[]>([])
  const snap = c.data.snapshot
  const folders = directories(snap)
  const paths = [...folders, ...Object.keys(snap.files)].sort((a, b) =>
    a.localeCompare(b, 'zh', { numeric: true }),
  )
  return (
    <aside className="file-tree">
      <div className="tree-head row tight">
        <span className="grow">文件</span>
        <button className="icon ghost" aria-label="新建文件" onClick={() => tool({ type: 'new' })}>
          <FilePlus />
        </button>
        <button className="icon ghost" aria-label="创建目录" onClick={() => tool({ type: 'folder' })}>
          <FolderPlus />
        </button>
        <button className="icon ghost" aria-label="项目查找" onClick={() => tool({ type: 'search' })}>
          <Search />
        </button>
      </div>
      {paths
        .filter((p) => !collapse.some((k) => p.startsWith(k + '/')))
        .map((path) => {
          const dir = folders.includes(path),
            name = path.split('/').at(-1)!
          const open = () =>
            dir
              ? toggle(collapse.includes(path) ? collapse.filter((p) => p !== path) : [...collapse, path])
              : c.open(path)
          return (
            <div key={path} className={'file-row' + (c.path === path ? ' chosen' : '')}>
              <div className="row tight" style={{ paddingLeft: 6 * (path.split('/').length - 1) }}>
                <button className="ghost grow" title={path} onClick={open}>
                  {dir ? collapse.includes(path) ? <ChevronRight /> : <ChevronDown /> : <FileCode />}
                  <span className="truncate">{name}</span>
                  {c.dirty.has(path) && <small>●</small>}
                </button>
                <button
                  className="icon ghost"
                  aria-label={name + ' 操作'}
                  onClick={() => choose(menu === path ? '' : path)}
                >
                  <MoreHorizontal />
                </button>
              </div>
              {path === menu && (
                <div className="tree-actions">
                  {dir && (
                    <button onClick={() => tool({ type: 'new', path: path + '/' })}>新建子文件</button>
                  )}
                  {(['rename', 'duplicate', 'delete'] as ToolName[]).map((t) => (
                    <button
                      key={t}
                      onClick={() => {
                        choose('')
                        tool({ type: t, path, isDir: dir })
                      }}
                    >
                      {titles[t]}
                    </button>
                  ))}
                  {!dir && <button onClick={() => download(snap.files[path], name)}>下载</button>}
                </div>
              )}
            </div>
          )
        })}
      <div className="stack tight tree-foot">
        <button onClick={() => tool({ type: 'targets' })}>运行目标 · {snap.targets.length}</button>
        {canImport && (
          <button onClick={() => tool({ type: 'import' })}>
            <Upload />
            批量导入
          </button>
        )}
        <button
          onClick={() =>
            c
              .save()
              .then((id) => {
                const a = document.createElement('a')
                a.href = '/api/snapshots/' + id + '/zip'
                a.download = 'codebench.zip'
                a.click()
              })
              .catch(fail)
          }
        >
          <Download />
          下载项目
        </button>
      </div>
    </aside>
  )
}

function Targets({
  c,
  close,
  languages,
}: {
  c: ProjectController
  close: () => void
  languages: LangID[]
}) {
  const [targets, set] = useState(c.data.snapshot.targets)
  const paths = Object.keys(c.data.snapshot.files)
  const [err, issue] = useState('')
  function edit(i: number, patch: Partial<RunTarget>) {
    set(targets.map((t, j) => (i === j ? { ...t, ...patch } : t)))
  }
  const add = () => {
    const entry = paths.find((path) => /\.(cpp|cc|cxx|py)$/.test(path)) || ''
    const id = 'target' + (targets.length + 1)
    set([
      ...targets,
      {
        id,
        entry,
        language: entry.endsWith('.py') ? 'python3' : c.data.snapshot.language,
        role: targets.length ? 'brute' : 'main',
        sources: [entry],
      },
    ])
  }
  return (
    <div className="stack">
      <p className="muted">
        每个目标是一份独立程序。可勾选所需头文件和其他源文件，不要把两个 main 一起编译。
      </p>
      {targets.map((t, i) => {
        const python = t.language === 'python3'
        const entries = paths.filter((p) => (python ? p.endsWith('.py') : /\.(cpp|cc|cxx)$/.test(p)))
        const sources = paths.filter((p) =>
          python ? p.endsWith('.py') : /\.(cpp|cc|cxx|h|hpp|hh|hxx)$/.test(p),
        )
        return (
          <section key={i} className="card stack">
            <div className="row wrap">
              <label className="grow">
                目标标识
                <input
                  minLength={1}
                  maxLength={64}
                  value={t.id}
                  onChange={(e) => edit(i, { id: e.target.value })}
                />
              </label>
              <label>
                用途
                <select value={t.role} onChange={(e) => edit(i, { role: e.target.value as Role })}>
                  {Object.entries(runRoles).map(([k, label]) => (
                    <option value={k} key={k}>
                      {label}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                语言
                <select
                  value={t.language}
                  onChange={(e) => {
                    const l = e.target.value as LangID
                    const entry =
                      paths.find((p) =>
                        l === 'python3' ? p.endsWith('.py') : /\.(cpp|cc|cxx)$/.test(p),
                      ) || ''
                    edit(i, { language: l, entry, sources: entry ? [entry] : [] })
                  }}
                >
                  {Object.entries(runLanguages).map(([k, label]) => (
                    <option disabled={!languages.includes(k as LangID)} key={k} value={k}>
                      {label}
                      {!languages.includes(k as LangID) ? ' · 未启用' : ''}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                入口
                <select
                  value={t.entry}
                  onChange={(e) =>
                    edit(i, {
                      entry: e.target.value,
                      sources: [
                        e.target.value,
                        ...t.sources.filter((s) => s !== t.entry && s !== e.target.value),
                      ],
                    })
                  }
                >
                  {!entries.length && <option value="">缺少源文件</option>}
                  {entries.map((p) => (
                    <option key={p}>{p}</option>
                  ))}
                </select>
              </label>
              <button
                aria-label="移除目标"
                className="icon negative"
                onClick={() => set(targets.filter((_, n) => n !== i))}
              >
                <Trash2 />
              </button>
            </div>
            <div className="row wrap">
              <small>编译文件</small>
              {sources.map((s) => (
                <Toggle
                  label={s}
                  key={s}
                  disabled={s === t.entry}
                  value={t.sources.includes(s)}
                  onChange={(v) =>
                    edit(i, { sources: v ? [...t.sources, s] : t.sources.filter((k) => k !== s) })
                  }
                />
              ))}
            </div>
          </section>
        )
      })}
      {err && <Banner>{err}</Banner>}
      <div className="between">
        <button onClick={add}>
          <Plus />
          添加独立程序
        </button>
        <button
          className="primary"
          onClick={() =>
            validate(c, { targets })
              .then(close)
              .catch((e) => issue(msg(e)))
          }
        >
          保存目标
        </button>
      </div>
    </div>
  )
}

export function Compare({ before, after }: { before: Snapshot; after: Snapshot }) {
  const keys = [...new Set([...Object.keys(before.files), ...Object.keys(after.files)])]
  const changed = keys.filter((k) => before.files[k] !== after.files[k])
  const [which, pick] = useState('')
  const file = keys.includes(which) ? which : changed[0] || keys[0]
  // A multi-megabyte stress file can otherwise render thousands of
  // spans and freeze the editor. Full versions remain downloadable.
  const tooLarge = Math.max(before.files[file]?.length || 0, after.files[file]?.length || 0) > 400000
  const delta = tooLarge
    ? undefined
    : diffLines(before.files[file] || '', after.files[file] || '', {
        timeout: 80,
        maxEditLength: 10000,
      })
  return (
    <div className="stack tight">
      <div className="row wrap">
        <span>
          原 v{before.version} → 对照 v{after.version}
        </span>
        <select aria-label="比较文件" value={file} onChange={(e) => pick(e.target.value)}>
          {keys.map((path) => (
            <option value={path} key={path}>
              {changed.includes(path) ? '● ' : ''}
              {path}
            </option>
          ))}
        </select>
      </div>
      <pre className="codebox code-diff">
        {delta
          ? delta.map((part, i) => (
              <span key={i} className={part.added ? 'inserted' : part.removed ? 'removed' : ''}>
                {part.value}
              </span>
            ))
          : '差异过大，请下载两个版本进行本地比较。'}
      </pre>
      <small className="muted">
        变动文件 {changed.length} 个 ·{' '}
        {JSON.stringify(before.targets) !== JSON.stringify(after.targets) ? '运行目标有改动' : '目标相同'} ·{' '}
        {before.cases.length} → {after.cases.length} 组用例
      </small>
    </div>
  )
}

function HistoryPicker({ c, close }: { c: ProjectController; close: () => void }) {
  const here = c.data.snapshot
  const [before, turn] = useState<number>()
  const [paths, choose] = useState<string[]>([])
  const { data, error } = useData<{
    versions: { id: number; version: number; reason: string; created_at: string }[]
    more: boolean
  }>('/workspaces/' + here.workspace + '/versions' + (before ? '?before=' + before : ''))
  const [id, pick] = useState(0)
  const { data: old, error: issue } = useData<Snapshot>(id ? '/snapshots/' + id : null)
  async function restore(partial = false) {
    if (!old) return
    await c.save()
    const snap = await post<Snapshot>('/workspaces/restore', {
      workspace: here.workspace,
      version: c.live.current.version,
      snapshot: old.id,
      paths: partial ? paths : undefined,
    })
    c.replace({ ...c.data, snapshot: snap })
    close()
    flash('已将旧版恢复为新的快照')
  }
  if (!data) return <Load error={error} />
  return (
    <div className="stack">
      {(before || data.more) && (
        <div className="between">
          <button
            type="button"
            disabled={!before}
            onClick={() => {
              turn(undefined)
              pick(0)
              choose([])
            }}
          >
            最新版本
          </button>
          <button
            type="button"
            disabled={!data.more}
            onClick={() => {
              turn(data.versions.at(-1)?.version)
              pick(0)
              choose([])
            }}
          >
            更早的版本
          </button>
        </div>
      )}
      <select
        aria-label="选择历史版本"
        value={id}
        onChange={(e) => {
          pick(+e.target.value)
          choose([])
        }}
      >
        <option value={0}>选择一个版本，与当前编辑内容比较</option>
        {data.versions.map((row) => (
          <option value={row.id} key={row.id}>
            v{row.version} · {row.reason} · {dateTime(row.created_at)}
          </option>
        ))}
      </select>
      {id > 0 &&
        (old ? (
          <>
            <Compare before={old} after={here} />
            <details>
              <summary>只恢复选中的文件或目录</summary>
              <div className="stack tight">
                <p className="muted">仅替换所选路径下的同名文件。当前运行目标、自测用例与其他文件保留。</p>
                {[...directories(old), ...Object.keys(old.files)].map((name) => (
                  <Toggle
                    key={name}
                    label={Object.hasOwn(old.files, name) ? name : name + '/'}
                    value={paths.includes(name)}
                    onChange={(on) => choose(on ? [...paths, name] : paths.filter((p) => p !== name))}
                  />
                ))}
                <button disabled={!paths.length} onClick={() => restore(true).catch(fail)}>
                  恢复所选 {paths.length} 项
                </button>
              </div>
            </details>
            <div className="row wrap">
              <button
                onClick={() =>
                  window.open('/api/snapshots/' + old.id + '/zip', '_blank', 'noopener,noreferrer')
                }
              >
                <Download />
                旧版项目
              </button>
              <button className="primary push" onClick={() => restore().catch(fail)}>
                <History />
                恢复为新版本
              </button>
            </div>
          </>
        ) : (
          <Load error={issue} />
        ))}
    </div>
  )
}

async function validate(c: ProjectController, changed: Partial<Project>, isImport = false) {
  const snapshot = c.live.current
  const payload = {
    files: snapshot.files,
    targets: snapshot.targets,
    folders: snapshot.folders,
    cases: snapshot.cases,
    ...changed,
  }
  await post('/workspaces/validate', payload)
  if (c.live.current.files !== snapshot.files) throw new Error('文件在预览期间发生变化，请再确认一次。')
  c.update(changed, isImport)
}

function ImportFiles({ c, close }: { c: ProjectController; close: () => void }) {
  const snapshot = c.data.snapshot
  const [bundle, load] = useState<Record<string, string>>({})
  const [folders, dirs] = useState<string[]>([])
  const [include, pick] = useState<string[]>([])
  const [error, issue] = useState('')
  async function files(e: ChangeEvent<HTMLInputElement>) {
    const entries = Array.from(e.target.files || [])
    if (entries.length > 128 || entries.reduce((a, b) => a + b.size, 0) > 13 * 1024 * 1024)
      throw new Error('一次最多 128 个文件，导入内容上限 12 MiB。')
    const found: Record<string, string> = {}
    let folders: string[] = []
    for (const f of entries) {
      if (f.name.toLowerCase().endsWith('.zip')) {
        const source = await post<Project>('/workspaces/zip', { archive: await readBase64(f) })
        for (const [path, text] of Object.entries(source.files)) {
          if (Object.hasOwn(found, path)) throw new Error('重复文件 ' + path)
          found[path] = text
        }
        folders = [...folders, ...source.folders]
      } else {
        const path = f.webkitRelativePath || f.name
        if (Object.hasOwn(found, path)) throw new Error('重复文件 ' + path)
        found[path] = new TextDecoder('utf-8', { fatal: true }).decode(await f.arrayBuffer())
      }
    }
    issue('')
    load(found)
    dirs(folders)
    pick(Object.keys(found).filter((k) => !Object.hasOwn(snapshot.files, k)))
  }
  async function confirm() {
    const files = { ...snapshot.files }
    for (const path of include) files[path] = bundle[path]
    await validate(c, { files, folders: Array.from(new Set([...snapshot.folders, ...folders])) }, true)
    await c.save()
    close()
    flash('已导入 ' + include.length + ' 个文件')
  }
  return (
    <div className="stack">
      <p className="muted">所选文件将保存在新版本。已存在的文件默认不覆盖，勾选后才会替换。</p>
      <input
        type="file"
        multiple
        aria-label="选择源码、数据或 ZIP"
        onChange={(e) => files(e).catch((e) => issue(msg(e)))}
      />
      {Object.entries(bundle).map(([path, text]) => (
        <div className="between" key={path}>
          <Toggle
            label={path}
            value={include.includes(path)}
            onChange={(v) => pick(v ? [...include, path] : include.filter((k) => k !== path))}
          />
          {Object.hasOwn(snapshot.files, path) && <Badge tone="warn">同名文件</Badge>}
          <small>{new Blob([text]).size} 字节</small>
        </div>
      ))}
      {error && <Banner>{error}</Banner>}
      <button
        className="primary"
        disabled={!include.length}
        onClick={() => confirm().catch((e) => issue(msg(e)))}
      >
        确认导入 {include.length} 项
      </button>
    </div>
  )
}

function Templates({
  c,
  insert,
  close,
  limited,
}: {
  c: ProjectController
  insert: (s: string) => void
  close: () => void
  limited: boolean
}) {
  const { data, error, refresh } = useData<{ items: Note[] }>('/notebook')
  const [name, set] = useState('')
  const options =
    data?.items.filter(
      (n) =>
        ['template', 'snippet'].includes(n.category) &&
        (!n.language || n.language === c.data.snapshot.language),
    ) || []
  async function add() {
    const snap = c.data.snapshot
    await post('/notebook', {
      title: name,
      category: 'template',
      language: snap.language,
      body: snap.files[c.path],
      ref: snap.problemId,
      snapshot: await c.save(),
    })
    set('')
    refresh()
  }
  return (
    <div className="stack">
      {!limited && (
        <div className="row">
          <input
            className="grow"
            placeholder="给当前文件中的模板起个名字"
            value={name}
            onChange={(e) => set(e.target.value)}
          />
          <button onClick={() => add().catch(fail)} disabled={!name.trim()}>
            存为模板
          </button>
        </div>
      )}
      {!data ? (
        <Load error={error} />
      ) : options.length ? (
        options.map((n) => (
          <details key={n.id}>
            <summary>
              {n.title} · v{n.version}
            </summary>
            <pre className="codebox">{n.body}</pre>
            <button
              onClick={() => {
                insert(n.body)
                close()
              }}
            >
              在光标处插入
            </button>
          </details>
        ))
      ) : (
        <Empty>当前语言暂无模板。</Empty>
      )}
    </div>
  )
}

function SearchFiles({
  c,
  jump,
  close,
}: {
  c: ProjectController
  jump: ProgramProps['jump']
  close: () => void
}) {
  const [q, type] = useState('')
  const matches: { file: string; line: number; column: number; text: string }[] = []
  if (q)
    for (const [file, content] of Object.entries(c.data.snapshot.files)) {
      const lines = content.split('\n')
      for (let i = 0; i < lines.length && matches.length < 100; i++) {
        const column = lines[i].indexOf(q)
        if (column >= 0)
          matches.push({ file, line: i + 1, column: column + 1, text: lines[i].slice(0, 140) })
      }
    }
  return (
    <div className="stack">
      <Query value={q} onChange={type} placeholder="项目内查找，最多显示 100 条" />
      {matches.map((row) => (
        <button
          className="ghost"
          key={row.file + ':' + row.line}
          onClick={() => {
            jump(row.file, row.line, row.column)
            close()
          }}
        >
          <strong>
            {row.file} · {row.line}
          </strong>
          <code className="truncate grow">{row.text}</code>
        </button>
      ))}
      {q && !matches.length && <Empty>没有匹配的文本。</Empty>}
    </div>
  )
}

type FileProps = {
  c: ProjectController
  tool: FileTool
  close: () => void
  insert: (s: string) => void
  jump: ProgramProps['jump']
  languages: LangID[]
  limited: boolean
}
export function FileDialog({ c, tool, close, insert, jump, languages, limited }: FileProps) {
  const { type, path = '', isDir } = tool
  const [name, set] = useState(type === 'duplicate' ? '' : path)
  const [error, issue] = useState('')
  const snapshot = c.data.snapshot
  async function submit() {
    const files = { ...snapshot.files }
    let targets = snapshot.targets,
      folders = snapshot.folders
    const original = path
    const dest = name.trim()
    const affected = (k: string) =>
      isDir ? k === original || k.startsWith(original + '/') : k === original
    const mapped = (k: string) => (affected(k) ? dest + k.slice(original.length) : k)
    if (type !== 'delete' && (!dest || Object.hasOwn(files, dest) || directories(snapshot).includes(dest)))
      throw new Error('请使用不冲突的新路径。')
    if (type === 'new') files[dest] = tool.content || ''
    else if (type === 'folder') folders = [...folders, dest]
    else if (type === 'delete') {
      for (const file of Object.keys(files)) if (affected(file)) delete files[file]
      folders = folders.filter((k) => !affected(k))
      targets = targets
        .filter((t) => !affected(t.entry))
        .map((t) => ({ ...t, sources: t.sources.filter((k) => !affected(k)) }))
    } else {
      if (isDir && dest.startsWith(original + '/')) throw new Error('请将目录移到自身以外。')
      const rename = type === 'rename'
      for (const file of Object.keys(files))
        if (affected(file)) {
          if (Object.hasOwn(files, mapped(file))) throw new Error('目标文件冲突。')
          files[mapped(file)] = files[file]
          if (rename) delete files[file]
        }
      folders = rename ? folders.map(mapped) : [...folders, ...folders.filter(affected).map(mapped)]
      if (rename)
        targets = targets.map((t) => ({ ...t, entry: mapped(t.entry), sources: t.sources.map(mapped) }))
    }
    await validate(c, { files, targets, folders })
    const active =
      type === 'new' || (type === 'duplicate' && !isDir)
        ? dest
        : type === 'rename'
          ? mapped(c.path)
          : c.path
    c.open(
      Object.hasOwn(files, active) ? active : Object.keys(files)[0],
      type === 'rename' ? c.tabs.map(mapped) : c.tabs,
    )
    close()
  }
  let content: ReactNode
  switch (type) {
    case 'targets':
      content = <Targets c={c} close={close} languages={languages} />
      break
    case 'import':
      content = <ImportFiles c={c} close={close} />
      break
    case 'versions':
      content = <HistoryPicker c={c} close={close} />
      break
    case 'search':
      content = <SearchFiles c={c} jump={jump} close={close} />
      break
    case 'templates':
      content = <Templates c={c} insert={insert} close={close} limited={limited} />
      break
    case 'conflict':
      content = c.remote ? (
        <div className="stack">
          <Banner>原版本已更新。下方从服务器新版对比到本地改动，两份都不会被静默覆盖。</Banner>
          <Compare before={c.remote} after={snapshot} />
          <div className="row wrap">
            <button
              onClick={() => {
                c.takeRemote(false)
                close()
              }}
            >
              放弃本地改动，载入新版
            </button>
            <button onClick={() => download(JSON.stringify(snapshot, null, 2), 'unsynced.json')}>
              下载本地副本
            </button>
            <button
              className="primary"
              onClick={() => {
                c.takeRemote(true)
                close()
              }}
            >
              确认将本地内容存为新版本
            </button>
          </div>
        </div>
      ) : (
        <Load error={c.message} retry={() => c.inspectConflict().catch(fail)} />
      )
      break
    default:
      content = (
        <form
          className="stack"
          onSubmit={(e) => {
            e.preventDefault()
            submit().catch((e) => issue(msg(e)))
          }}
        >
          {type === 'delete' ? (
            <Banner>移除 {path} 以及指向它的目标与依赖。可从版本历史恢复。</Banner>
          ) : (
            <label>
              工作区相对路径
              <input
                autoFocus
                value={name}
                onChange={(e) => set(e.target.value)}
                placeholder={type === 'folder' ? 'cases/regression' : 'include/common.hpp'}
                required
              />
            </label>
          )}
          {tool.content && <pre className="codebox">{tool.content}</pre>}
          {error && <Banner>{error}</Banner>}
          <button className="primary">确认{type === 'delete' ? '移除' : '保存'}</button>
        </form>
      )
  }
  return (
    <Modal
      wide={['targets', 'versions', 'conflict', 'search'].includes(type)}
      onClose={close}
      title={titles[type]}
    >
      {content}
    </Modal>
  )
}
