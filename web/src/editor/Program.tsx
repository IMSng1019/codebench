import { Component, lazy, Suspense, useRef, useState, type RefObject, type ReactNode } from 'react'
import {
  Bot,
  Cloud,
  CloudAlert,
  CloudCheck,
  Download,
  Ellipsis,
  FileCode2,
  Files,
  FlaskConical,
  History,
  Keyboard,
  LoaderCircle,
  Minus,
  PanelsTopLeft,
  Play,
  Plus,
  Search,
  Settings2,
  Upload,
  X,
} from 'lucide-react'
import { useSite } from '../site'
import { download, fail, flash, Modal, Toggle } from '../ui'
import { FileDialog, type FileTool, Tree } from './FileTools'
import type { ProjectController } from './useProject'
import type { EditorCommands } from './CodeEditor'
import type { LangID, RunPanelRef, RunStatus } from '../runs'
const Editor = lazy(() => import('./CodeEditor'))

class EditorBoundary extends Component<{ children: ReactNode; fallback: () => void }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() {
    return { failed: true }
  }
  componentDidCatch() {
    this.props.fallback()
  }
  render() {
    return this.state.failed ? null : this.props.children
  }
}

export function SyncState({
  controller: c,
  conflict,
}: {
  controller: ProjectController
  conflict: () => void
}) {
  const states = {
    changed: '待保存',
    synced: '已同步',
    saving: '保存中',
    offline: '离线待保存',
    conflict: '版本冲突',
    rejected: '保存失败',
  }
  const Icon =
    c.sync === 'synced'
      ? CloudCheck
      : c.sync === 'saving'
        ? LoaderCircle
        : c.sync === 'changed'
          ? Cloud
          : CloudAlert
  return (
    <button
      className={'sync-state ghost ' + c.sync}
      title={c.message || '保存 · Ctrl + S'}
      onClick={() =>
        c.sync === 'conflict'
          ? conflict()
          : c
              .save(true)
              .then(() => flash('已同步'))
              .catch(fail)
      }
    >
      <Icon className={c.sync === 'saving' ? 'spin' : ''} />
      {states[c.sync]} <span className="mono">v{c.data.snapshot.version}</span>
    </button>
  )
}
export type ProgramProps = {
  c: ProjectController
  commands: RefObject<EditorCommands | null>
  run: RefObject<RunPanelRef | null>
  ask: (selection?: string) => void
  jump: (file: string, line: number, column?: number) => void
  status: RunStatus
  tool?: FileTool
  show: (t?: FileTool) => void
}
export function Program({ c, commands, run, ask, jump, status, tool, show }: ProgramProps) {
  const { user, preferences } = useSite()
  const [menu, toggle] = useState(false)
  const [font, size] = useState(user.prefs.font || 15)
  const [tree, display] = useState(user.prefs.showTree ?? Object.keys(c.data.snapshot.files).length > 1)
  const [cursor, pos] = useState<[number, number]>([1, 1])
  const [plain, basic] = useState(window.innerWidth < 540)
  const [help, shortcuts] = useState(false)
  const textarea = useRef<HTMLTextAreaElement>(null)
  const { problem, snapshot: s, contest, rules, independent } = c.data
  const canImport = !independent && (!contest || rules.import),
    canTemplate = !independent && (!contest || rules.templates)
  const languages = status.languages.length ? status.languages : ['cpp17' as LangID]
  function insert(body: string) {
    if (plain) {
      const el = textarea.current!
      el.setRangeText(body, el.selectionStart, el.selectionEnd, 'end')
      c.changeFile(c.path, el.value)
    } else commands.current?.insert(body)
  }
  function choose(t: FileTool) {
    show(t)
    toggle(false)
  }
  function execute() {
    run.current?.runSamples()
  }
  function prompt() {
    const text = plain
      ? textarea.current!.value.slice(textarea.current!.selectionStart, textarea.current!.selectionEnd)
      : commands.current?.selected()
    ask(text || '')
  }
  async function save() {
    await c.save(true)
    flash('已同步至 v' + c.live.current.version)
  }
  return (
    <div className="program">
      <div className="program-bar">
        <button
          className="icon ghost"
          aria-label="文件树"
          title="文件树"
          aria-pressed={tree}
          onClick={() => {
            display(!tree)
            preferences({ prefs: { showTree: !tree } }).catch(fail)
          }}
        >
          <Files />
        </button>
        <div className="editor-tabs">
          {c.tabs.map((f) => (
            <div key={f} className={'editor-tab ' + (c.path === f ? 'current' : '')}>
              <button title={f} onClick={() => c.open(f)}>
                <span className="file-type">
                  {f.endsWith('.py') ? 'Py' : /\.(cpp|hpp|h|cc)$/.test(f) ? 'C++' : 'TXT'}
                </span>
                {f.split('/').at(-1)}
                {c.dirty.has(f) && <span className="needed">●</span>}
              </button>
              {c.tabs.length > 1 && (
                <button aria-label={'关闭 ' + f} onClick={() => c.close(f)}>
                  <X />
                </button>
              )}
            </div>
          ))}
        </div>
        <button
          className="icon ghost"
          aria-label="添加文件"
          title="添加文件"
          onClick={() => choose({ type: 'new' })}
        >
          <Plus />
        </button>
        <div className="program-tools push">
          {canTemplate && (
            <button className="ghost caption" onClick={() => choose({ type: 'templates' })}>
              模板
            </button>
          )}
          {!independent && !contest && (
            <button
              className="icon ghost"
              title="版本历史"
              aria-label="版本历史"
              onClick={() => choose({ type: 'versions' })}
            >
              <History />
            </button>
          )}
          <button
            className="icon ghost"
            aria-label="编辑选项"
            title="编辑选项"
            onClick={() => toggle(!menu)}
          >
            <Ellipsis />
          </button>
          <button
            className="primary"
            disabled={!status.available || (!!contest && !rules.selfTest)}
            title={status.reason || 'Ctrl + Enter'}
            onClick={execute}
          >
            <Play size={14} fill="currentColor" />
            {problem.samples.length ? '运行样例' : '运行自测'}
          </button>
        </div>
        {menu && (
          <>
            <div className="menu-shield" onClick={() => toggle(false)} />
            <div className="pop editor-menu">
              <div className="row between font-controls">
                <span>字号</span>
                <button
                  className="icon"
                  disabled={font <= 11}
                  onClick={() => {
                    size(font - 1)
                    preferences({ prefs: { font: font - 1 } }).catch(fail)
                  }}
                >
                  <Minus />
                </button>
                {font}
                <button
                  className="icon"
                  disabled={font >= 28}
                  onClick={() => {
                    size(font + 1)
                    preferences({ prefs: { font: font + 1 } }).catch(fail)
                  }}
                >
                  <Plus />
                </button>
              </div>
              <button onClick={() => choose({ type: 'targets' })}>
                <Settings2 />
                运行目标与依赖
              </button>
              <button onClick={() => choose({ type: 'search' })}>
                <Search />
                项目内查找
              </button>
              {canTemplate && (
                <button onClick={() => choose({ type: 'templates' })}>
                  <FileCode2 />
                  个人模板与片段
                </button>
              )}
              {canImport && (
                <button onClick={() => choose({ type: 'import' })}>
                  <Upload />
                  导入源码与用例
                </button>
              )}
              <button
                onClick={() => {
                  download(s.files[c.path], c.path.split('/').at(-1)!)
                  toggle(false)
                }}
              >
                <Download />
                下载当前文件
              </button>
              <button
                onClick={() => {
                  basic(!plain)
                  toggle(false)
                }}
              >
                <PanelsTopLeft />
                {plain ? '启用 Monaco' : '基础文本编辑'}
              </button>
              <button
                onClick={() => {
                  shortcuts(true)
                  toggle(false)
                }}
              >
                <Keyboard />
                快捷键与编辑能力
              </button>
            </div>
          </>
        )}
      </div>
      <div className="program-row">
        {tree && <Tree controller={c} tool={choose} canImport={canImport} />}
        <div className="editing-region">
          {plain ? (
            <textarea
              aria-label="基础文本编辑"
              key={c.path}
              ref={textarea}
              spellCheck={false}
              className="plain-edit"
              style={{ fontSize: font }}
              value={s.files[c.path]}
              onChange={(e) => c.changeFile(c.path, e.target.value)}
            />
          ) : (
            <EditorBoundary
              fallback={() => {
                basic(true)
                flash('编辑器资源暂不可用，已切换基础编辑，文件仍可保存。', 'info')
              }}
            >
              <Suspense fallback={<div className="load">正在加载本地编辑器…</div>}>
                <Editor
                  commands={commands}
                  path={c.path}
                  workspace={s.workspace}
                  files={s.files}
                  view={c.view}
                  font={font}
                  onChange={c.changeFile}
                  onCursor={(line, col) => {
                    c.positionChanged()
                    pos((old) => (old[0] === line && old[1] === col ? old : [line, col]))
                  }}
                  onRun={execute}
                  onSave={() => save().catch(fail)}
                  onAsk={contest ? undefined : prompt}
                />
              </Suspense>
            </EditorBoundary>
          )}
        </div>
      </div>
      <div className="status-line">
        <span className="truncate">
          {c.path} · {plain ? '基础编辑' : '行 ' + cursor[0] + '，列 ' + cursor[1]}
        </span>
        {!contest && !independent && (
          <button className="text" onClick={() => run.current?.showLabs()}>
            <FlaskConical />
            创建对拍
          </button>
        )}
        {!contest && (
          <button className="text" onClick={prompt}>
            <Bot />
            问选中代码
          </button>
        )}
        <button className="text push" onClick={() => shortcuts(true)}>
          UTF-8 · 词语补全
        </button>
      </div>
      {tool && (
        <FileDialog
          c={c}
          tool={tool}
          close={() => show(undefined)}
          insert={insert}
          jump={jump}
          languages={languages}
          limited={!!contest}
        />
      )}
      {help && (
        <Modal title="编辑能力和快捷键" onClose={() => shortcuts(false)}>
          <div className="stack">
            <p>
              Monaco
              使用本地语法高亮、括号匹配和当前文件的词语补全，未接入语言服务器。编译后点击报错位置跳转。基础文本编辑模式提供普通输入与选择。
            </p>
            <table>
              <tbody>
                {[
                  ['Ctrl + S', '保存版本'],
                  ['Ctrl + Enter', '运行样例'],
                  ['Ctrl + F / H', '查找 / 替换'],
                  ['Ctrl + Shift + I', '向 AI 老师提问'],
                  ['Alt + Z', '自动换行'],
                  ['Ctrl + M', '切换 Tab 焦点'],
                ].map(([k, label]) => (
                  <tr key={k}>
                    <td>{label}</td>
                    <td>
                      <kbd>{k}</kbd>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <Toggle
              label="自动换行"
              value={!!user.prefs.wrap}
              onChange={(wrap) => preferences({ prefs: { wrap } }).catch(fail)}
            />
            <Toggle
              label="显示行号"
              value={user.prefs.lineNumbers !== false}
              onChange={(lineNumbers) => preferences({ prefs: { lineNumbers } }).catch(fail)}
            />
          </div>
        </Modal>
      )}
    </div>
  )
}
