import { useEffect, useRef, useState } from 'react'
import {
  ArrowRight,
  CheckCheck,
  ChevronDown,
  ChevronUp,
  ClipboardCheck,
  CloudAlert,
  CodeXml,
  FileCode2,
  FilePlus2,
  FlaskConical,
  Maximize2,
  Minimize2,
  PanelsLeftRight,
  Plus,
  Trophy,
  X,
} from 'lucide-react'
import { api, post } from './api'
import {
  CopyButton,
  dateTime,
  download,
  Empty,
  External,
  fail,
  flash,
  go,
  Heading,
  Load,
  Modal,
  msg,
  useData,
  work,
} from './ui'
import { newDraft, openPaperPractice, useSite } from './site'
import { draftKind } from './practice'
import { problemUrl } from './original'
import { NewProblem } from './Bank'
import { AttemptModal } from './Review'
import {
  RunPanel,
  runLanguages,
  type LangID,
  type RunDetails,
  type RunPanelRef,
  type RunStatus,
} from './runs'
import type { Attempt, Draft, ProjectState, Snapshot } from './types'
import type { EditorCommands } from './editor/CodeEditor'
import { Program, SyncState } from './editor/Program'
import { Divider } from './editor/Divider'
import { Compare, type FileTool } from './editor/FileTools'
import { Reading, type AskRequest } from './editor/Reading'
import { fetchProject, useProject } from './editor/useProject'
import './editor/editor.css'

export function Desk() {
  const { data, error } = useData<{ items: Draft[] }>('/workspaces')
  const [add, show] = useState(false)
  return (
    <>
      <Heading title="工作台" sub="从已有草稿继续，或直接创建一个空白文件。">
        <button onClick={() => show(true)}>
          <Plus />
          从题号开始
        </button>
        <button className="primary" onClick={() => newDraft().catch(fail)}>
          <FilePlus2 />
          新建草稿
        </button>
      </Heading>
      <div className="split-page">
        <section className="card stack">
          <div className="section-head">
            <h2>最近工作区</h2>
            <button className="link" onClick={() => go('bank')}>
              题库
              <ArrowRight />
            </button>
          </div>
          {!data ? (
            <Load error={error} />
          ) : data.items.length ? (
            data.items.map((item) => (
              <button
                className="desk-item"
                key={item.workspace}
                onClick={() => go('work', 'w' + item.workspace)}
              >
                <span className="tile-symbol">
                  <FileCode2 />
                </span>
                <div className="grow truncate">
                  <strong>{item.title}</strong>
                  <div className="muted small">
                    {draftKind(item)}
                    {item.kind !== 'quiz' && ' · ' + runLanguages[item.language] + ' · v' + item.version}
                  </div>
                </div>
                <small className="muted">{dateTime(item.updated)}</small>
                <ChevronDown className="rotated" />
              </button>
            ))
          ) : (
            <Empty>
              还没有草稿。<button onClick={() => work('library')}>从图书馆的借还记录开始</button>
            </Empty>
          )}
        </section>
        <aside className="stack">
          <div className="card stack">
            <h2>第一次搭对拍</h2>
            <p className="muted">
              用降温次数练习发现反例、缩小输入和回归。实验独立保存，会记作接触过降温题解法。
            </p>
            <button onClick={() => go('work', 'lab', 'single')}>
              <CodeXml />
              单文件双函数穷举
            </button>
            <button onClick={() => go('work', 'lab', 'multi')}>
              <FlaskConical />
              创建多程序对拍
            </button>
            <button className="link" onClick={() => go('lesson', 'icpc-6')}>
              先看手册里的步骤
            </button>
          </div>
          <div className="card stack">
            <h2>限时训练</h2>
            <p className="muted">单机练习或按本场规则限制工具。</p>
            <button onClick={() => go('contest')}>
              <Trophy />
              创建比赛
            </button>
          </div>
        </aside>
      </div>
      {add && <NewProblem close={() => show(false)} />}
    </>
  )
}

export function Workbench({ id, extra }: { id: string; extra?: string }) {
  const [first, set] = useState<ProjectState>()
  const [error, issue] = useState('')
  const [seq, retry] = useState(0)
  const { activity } = useSite()
  useEffect(() => {
    let alive = true
    issue('')
    async function get() {
      const old = extra?.startsWith('snapshot-')
        ? await api<Snapshot>('/snapshots/' + extra.slice(9))
        : null
      const result = await fetchProject(old ? 'w' + old.workspace : id, extra)
      if (alive) {
        if (id === 'lab' || extra === 'example')
          history.replaceState(null, '', '#/work/w' + result.snapshot.workspace)
        set(result)
      }
    }
    get().catch((e) => alive && issue(msg(e)))
    return () => {
      alive = false
    }
  }, [id, extra, seq])
  if (!first)
    return (
      <div className="stack">
        <Load error={error} retry={() => retry((n) => n + 1)} />
        {error && (
          <button className="link" onClick={() => go(activity.contest ? 'contest' : 'work')}>
            返回工作台
          </button>
        )}
      </div>
    )
  return <Workspace first={first} extra={extra} />
}

const emptyStatus: RunStatus = {
  available: false,
  languages: [],
  environments: {},
  reason: '正在检查隔离环境',
}
function Workspace({ first, extra }: { first: ProjectState; extra?: string }) {
  const c = useProject(first)
  const { user, preferences, activity, reload, bankView } = useSite()
  const { problem, snapshot, independent, contest, rules, experiment } = c.data
  const quiz = !!problem.quiz && !contest
  const [paper, paperMode] = useState(quiz && !extra?.startsWith('run-') && !extra?.startsWith('snapshot-'))
  const [split, divide] = useState(user.prefs.split || 42),
    [panel, resize] = useState(user.prefs.panel || 35)
  const [focused, focus] = useState(false),
    [hidden, hide] = useState(false)
  const [narrow, tab] = useState('statement')
  const [tool, show] = useState<FileTool>()
  const [status, report] = useState(emptyStatus)
  const [ask, teach] = useState<AskRequest>()
  const [lesson, read] = useState('')
  const [finish, complete] = useState(false)
  const [needHelp, confirm] = useState(false)
  const [add, create] = useState(false)
  const [tabs, setTabs] = useState<Draft[]>([])
  const [result, setResult] = useState<RunDetails>()
  const [answered, recordQuiz] = useState(!!first.quizResponse?.correct)
  const [compare, historyOpen] = useState<Snapshot>()
  const board = useRef<HTMLDivElement>(null),
    test = useRef<HTMLDivElement>(null)
  const commands = useRef<EditorCommands | null>(null),
    runs = useRef<RunPanelRef | null>(null)
  const reversed = !!user.prefs.swapped
  const allowed = !independent && !contest
  const isCourse = problem.platform === 'local' && problem.kind === 'code' && !contest
  const currentWorkspace = snapshot.workspace
  const openTabs = user.prefs.lastTabs
  useEffect(() => {
    let valid = true
    if (!allowed) return
    api<{ items: Draft[] }>('/workspaces')
      .then(({ items }) => {
        if (!valid) return
        const list = (openTabs || []).filter((id) => id !== currentWorkspace).slice(-7)
        const byId = (id: number) => items.find((item) => item.workspace === id)
        const other = list.map(byId).filter((v): v is Draft => !!v && v.problemId !== problem.id)
        if (byId(currentWorkspace)) other.push(byId(currentWorkspace)!)
        setTabs(other)
        const ids = other.map((k) => k.workspace)
        if (ids.join() != openTabs?.join()) preferences({ prefs: { lastTabs: ids } }).catch(fail)
      })
      .catch(fail)
    return () => {
      valid = false
    }
  }, [currentWorkspace, allowed])
  useEffect(() => {
    if (extra?.startsWith('run-')) runs.current?.showHistory(extra.slice(4))
    if (extra?.startsWith('snapshot-'))
      api<Snapshot>('/snapshots/' + extra.slice(9))
        .then(historyOpen)
        .catch(fail)
  }, [extra])
  useEffect(() => {
    if (!contest || activity.contest?.focus === problem.id) return
    post('/contests/' + contest, { action: 'focus', ref: problem.id }).catch(fail)
  }, [contest, problem.id])
  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.isComposing) return
      if ((e.ctrlKey || e.metaKey) && e.key === 's') {
        e.preventDefault()
        c.save(true).catch(fail)
      }
      if (e.altKey && e.key === '1') {
        e.preventDefault()
        tab('statement')
        focus(false)
      }
      if (e.altKey && e.key === '2') {
        e.preventDefault()
        paperMode(false)
        tab('code')
      }
      if (e.altKey && e.key === '3') {
        e.preventDefault()
        paperMode(false)
        expand()
      }
      if (e.key === 'Escape' && !document.querySelector('dialog[open]')) {
        focus(false)
        teach(undefined)
      }
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [c.save])
  const after = (action: () => void) => c.save(true).then(action).catch(fail)
  function openAfterSave(id: string, mode?: string) {
    after(() => go('work', id, mode))
  }
  function closeTab(id: number) {
    const other = tabs.filter((t) => t.workspace !== id)
    if (!other.length) return
    setTabs(other)
    preferences({ prefs: { lastTabs: other.map((t) => t.workspace) } }).catch(fail)
    if (currentWorkspace === id) openAfterSave('w' + other.at(-1)!.workspace)
  }
  function expand() {
    hide(false)
    tab('results')
  }
  function jump(file: string, line: number, column?: number) {
    const path = Object.hasOwn(snapshot.files, file)
      ? file
      : Object.keys(snapshot.files)
          .filter((k) => file.endsWith('/' + k))
          .sort((a, b) => b.length - a.length)[0]
    if (!path) return flash('当前版本中没有这个文件。', 'info')
    c.open(path)
    paperMode(false)
    tab('code')
    requestAnimationFrame(() => commands.current?.jump(line, column))
  }
  function askTeacher(a: AskRequest) {
    if (contest) return
    if (independent) {
      confirm(true)
      return
    }
    tab('statement')
    focus(false)
    c.save()
      .then(() => teach(a))
      .catch(fail)
  }
  function see(id: string) {
    tab('statement')
    focus(false)
    read(id || '__all__')
  }
  async function convert() {
    await c.save(true)
    await post('/check', { action: 'convert', attempt: snapshot.attempt, confirmed: true })
    window.dispatchEvent(new Event('cb:activity'))
    confirm(false)
    reload()
    flash('已保留独立尝试，现在可以查看提示或使用老师。')
  }
  function done(r: Attempt) {
    complete(false)
    window.dispatchEvent(new Event('cb:activity'))
    reload()
    if (r.status === 'paused' || r.status === 'skipped') go('today')
    else go('review', r.id)
  }
  const changeLanguage = (language: LangID) => {
    c.activate({ workspace: currentWorkspace, language })
      .then(() => {
        setResult(undefined)
        history.replaceState(null, '', '#/work/w' + c.live.current.workspace)
      })
      .catch(fail)
  }
  function completed(run: RunDetails) {
    if (run.mode === 'course') setResult(run)
  }
  const visibleLang = [...new Set([...status.languages, snapshot.language])]
  const entry = snapshot.targets.find((t) => t.role === 'main')?.entry
  const passed = quiz
    ? answered
    : c.sync === 'synced' &&
      (result
        ? result.verdict === 'PASS' && result.snapshot === snapshot.id
        : c.data.verified && first.snapshot.id === snapshot.id)
  const localNotice = !!(c.sync === 'offline' || c.sync === 'conflict' || c.sync === 'rejected')
  return (
    <div
      className={
        'workspace narrow-' +
        narrow +
        (focused ? ' focused' : '') +
        (reversed ? ' swapped' : '') +
        (paper ? ' paper' : '')
      }
    >
      <div className="project-strip">
        <div className="problem-tabs">
          {allowed && tabs.length ? (
            tabs.map((t) => (
              <div
                key={t.workspace}
                className={'ptab' + (t.workspace === currentWorkspace ? ' active' : '')}
              >
                <button className="ghost" title={t.title} onClick={() => openAfterSave('w' + t.workspace)}>
                  <span className="truncate">{t.title}</span>
                </button>
                {tabs.length > 1 && (
                  <button
                    className="ghost icon"
                    aria-label={'关闭 ' + t.title}
                    onClick={() => closeTab(t.workspace)}
                  >
                    <X />
                  </button>
                )}
              </div>
            ))
          ) : contest && activity.contest ? (
            activity.contest.problems.map((ref, i) => (
              <button
                className={ref === problem.id ? 'selected' : 'ghost'}
                key={ref}
                onClick={() => openAfterSave(ref)}
              >
                {String.fromCharCode(65 + i)}
                {ref === problem.id ? ' · ' + problem.title : ''}
              </button>
            ))
          ) : (
            <strong className="truncate">{problem.title}</strong>
          )}
          {allowed && (
            <button className="icon ghost" aria-label="添加题目" onClick={() => create(true)}>
              <Plus />
            </button>
          )}
        </div>
        <div className="project-actions">
          {quiz && (
            <button
              disabled={paper ? false : localNotice}
              onClick={() => {
                if (paper) {
                  paperMode(false)
                  tab('code')
                } else
                  after(() => {
                    focus(false)
                    tab('statement')
                    paperMode(true)
                  })
              }}
            >
              <CodeXml />
              {paper ? '打开代码区' : '收起代码区'}
            </button>
          )}
          {!paper && (
            <>
              <SyncState controller={c} conflict={() => show({ type: 'conflict' })} />
              <select
                aria-label="工作区语言"
                value={snapshot.language}
                onChange={(e) => changeLanguage(e.target.value as LangID)}
              >
                {visibleLang.map((l) => (
                  <option key={l} value={l}>
                    {runLanguages[l]}
                  </option>
                ))}
              </select>
              {entry && <CopyButton text={snapshot.files[entry]} label="复制代码" />}
              {problemUrl(problem) && <External url={problem.url}>打开原题</External>}
              {allowed && (
                <button
                  className="ghost action-prepare"
                  onClick={() => {
                    runs.current?.showPrepare()
                    expand()
                  }}
                >
                  <ClipboardCheck />
                  准备提交
                </button>
              )}
            </>
          )}
          {contest ? (
            <button onClick={() => after(() => go('contest', contest))}>
              <Trophy />
              比赛面板
            </button>
          ) : (
            <button className="finish-action" onClick={() => complete(true)}>
              {passed && <CheckCheck />}
              {independent ? '交卷' : '复盘'}
            </button>
          )}
          {!paper && (
            <>
              <button
                className="icon ghost"
                aria-label="左右互换"
                title="左右互换"
                onClick={() => preferences({ prefs: { swapped: !reversed } }).catch(fail)}
              >
                <PanelsLeftRight />
              </button>
              <button
                className="icon ghost"
                aria-label="专注写代码"
                title="专注写代码"
                onClick={() => {
                  tab('code')
                  focus(!focused)
                }}
              >
                {focused ? <Minimize2 /> : <Maximize2 />}
              </button>
            </>
          )}
        </div>
      </div>
      {localNotice && (
        <div className="unsynced row">
          <CloudAlert />
          {c.sync === 'offline' ? '网络中断，改动保留在本页。恢复连接后会重试。' : c.message}
          <button onClick={() => download(JSON.stringify(snapshot, null, 2), 'codebench-unsaved.json')}>
            下载当前改动
          </button>
          {c.sync === 'conflict' ? (
            <button onClick={() => show({ type: 'conflict' })}>比较版本</button>
          ) : (
            <button onClick={() => c.save().catch(fail)}>重试</button>
          )}
        </div>
      )}
      <div className="mobile-tools">
        {['statement', 'code', 'results'].map((k, i) => (
          <button
            key={k}
            aria-pressed={k === narrow}
            onClick={() => {
              tab(k)
              focus(false)
              hide(false)
            }}
          >
            {['题面', '代码', '自测'][i]}
          </button>
        ))}
      </div>
      <div className="board" ref={board}>
        <div className="reading-col" style={{ flexBasis: paper ? '100%' : split + '%' }}>
          <Reading
            c={c}
            run={runs}
            jump={jump}
            ask={ask}
            closeAsk={() => teach(undefined)}
            request={askTeacher}
            show={show}
            lesson={lesson}
            see={see}
            complete={() => complete(true)}
            onQuiz={recordQuiz}
            assistance={() => confirm(true)}
            expand={expand}
            openAfterSave={openAfterSave}
          />
        </div>
        {!paper && (
          <>
            <Divider
              axis="x"
              container={board}
              reversed={reversed}
              label="题面宽度"
              value={split}
              low={24}
              high={76}
              reset={42}
              onChange={divide}
              onSave={(split) => preferences({ prefs: { split } }).catch(fail)}
            />
            <div className="editor-col" ref={test}>
              <div className="editor-code">
                <Program
                  c={c}
                  key={currentWorkspace}
                  commands={commands}
                  run={runs}
                  jump={jump}
                  status={status}
                  tool={tool}
                  show={show}
                  ask={(selection) => askTeacher({ selection })}
                />
              </div>
              <div className="panel-edge">
                {!hidden && (
                  <Divider
                    axis="y"
                    container={test}
                    reversed
                    label="测试面板高度"
                    value={panel}
                    low={14}
                    high={72}
                    reset={35}
                    onChange={resize}
                    onSave={(panel) => preferences({ prefs: { panel } }).catch(fail)}
                  />
                )}
                <button
                  className="collapse-panel"
                  title={hidden ? '展开自测' : '收起自测'}
                  aria-label={hidden ? '展开自测' : '收起自测'}
                  onClick={() => hide(!hidden)}
                >
                  {hidden ? (
                    <>
                      <ChevronUp />
                      自测
                    </>
                  ) : (
                    <ChevronDown />
                  )}
                </button>
              </div>
              <div
                className={'testing-col' + (hidden ? ' collapsed' : '')}
                style={{ flexBasis: panel + '%' }}
              >
                <RunPanel
                  key={currentWorkspace}
                  ref={runs}
                  problemId={problem.id}
                  snapshotId={snapshot.id}
                  files={snapshot.files}
                  targets={snapshot.targets}
                  cases={snapshot.cases}
                  samples={problem.samples}
                  course={isCourse}
                  restricted={contest ? 'contest' : independent ? 'independent' : null}
                  allowDebug={!contest || rules.debug}
                  allowRun={!contest || rules.selfTest}
                  allowImport={allowed || (!!contest && rules.import)}
                  experiment={experiment}
                  save={c.save}
                  onCasesChange={(cases) => c.update({ cases })}
                  onJump={jump}
                  onAddFile={(path, content) => show({ type: 'new', path, content })}
                  onLab={(_, key) => openAfterSave('lab', key)}
                  onAsk={contest ? undefined : (material) => askTeacher({ material })}
                  onResult={completed}
                  onStatus={report}
                  onLesson={see}
                  onPaperPractice={
                    allowed && !quiz ? () => after(() => openPaperPractice(bankView)) : undefined
                  }
                  onExpand={expand}
                />
              </div>
            </div>
          </>
        )}
      </div>
      {needHelp && (
        <Modal title="转为练习？" onClose={() => confirm(false)}>
          <div className="stack">
            <p>独立检测会在此处留下一段记录。确认后沿用当前草稿，另开一次练习，并按实际获得的帮助记录。</p>
            <div className="row">
              <button onClick={() => confirm(false)}>继续独立思考</button>
              <button className="primary" onClick={() => convert().catch(fail)}>
                确认转入练习
              </button>
            </div>
          </div>
        </Modal>
      )}
      {finish && snapshot.attempt && (
        <AttemptModal
          id={snapshot.attempt}
          problem={problem}
          close={() => complete(false)}
          done={done}
          flush={() => c.save(true)}
        />
      )}
      {compare && (
        <Modal title="笔记关联版本" wide onClose={() => historyOpen(undefined)}>
          <Compare before={compare} after={snapshot} />
        </Modal>
      )}
      {add && <NewProblem close={() => create(false)} />}
    </div>
  )
}
