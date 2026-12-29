import { createRoot } from 'react-dom/client'
import { lazy, Suspense, useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import './style.css'
import {
  BookOpen,
  ChartNoAxesCombined,
  CheckCircle2,
  ChevronDown,
  CircleUserRound,
  CodeXml,
  Files,
  History,
  LogOut,
  Map as MapIcon,
  Menu,
  Moon,
  PanelsTopLeft,
  Settings,
  ShieldCheck,
  Sun,
  Trophy,
  X,
  Brain,
  Clock3,
} from 'lucide-react'
import { Auth } from './Auth'
import { api, post, setActor } from './api'
import { Brand, fail, flash, go, Load, msg, period, useData, work } from './ui'
import { Site, blankCatalog, flushLessons, type SiteData } from './site'
import type { Activity, Catalog, Dashboard, User } from './types'
import type { CourseView } from './learningPath'
import type { BankView } from './practice'
import { Today } from './Today'
const SkillMap = lazy(() => import('./Map').then((m) => ({ default: m.SkillMap })))
const GrowthPage = lazy(() => import('./Map').then((m) => ({ default: m.GrowthPage })))
const Courses = lazy(() => import('./Courses').then((m) => ({ default: m.Courses })))
const Reader = lazy(() => import('./Courses').then((m) => ({ default: m.Reader })))
const BankPage = lazy(() => import('./Bank').then((m) => ({ default: m.BankPage })))
const Workbench = lazy(() => import('./Workbench').then((m) => ({ default: m.Workbench })))
const Desk = lazy(() => import('./Workbench').then((m) => ({ default: m.Desk })))
const Review = lazy(() => import('./Review').then((m) => ({ default: m.Review })))
const NotebookPage = lazy(() => import('./Review').then((m) => ({ default: m.NotebookPage })))
const ContestPage = lazy(() => import('./Contest').then((m) => ({ default: m.ContestPage })))
const SettingsPage = lazy(() => import('./Settings').then((m) => ({ default: m.SettingsPage })))
const AdminPage = lazy(() => import('./Settings').then((m) => ({ default: m.AdminPage })))
const MemoryPage = lazy(() => import('./tutor').then((m) => ({ default: m.MemoryPage })))

const nav = [
  ['today', '今天', PanelsTopLeft],
  ['map', '学习地图', MapIcon],
  ['courses', '课程与技巧', BookOpen],
  ['bank', '题库', Files],
  ['work', '工作台', CodeXml],
  ['review', '复盘', History],
] as const
const channel = typeof BroadcastChannel === 'undefined' ? null : new BroadcastChannel('cb-account')
const activityChannel = typeof BroadcastChannel === 'undefined' ? null : new BroadcastChannel('cb-activity')
function route() {
  try {
    return (location.hash.slice(2) || 'today').split('/').map(decodeURIComponent)
  } catch {
    return ['today']
  }
}

function App() {
  const [user, setUser] = useState<User | null>()
  const [error, setError] = useState('')
  const [notice, setNotice] = useState<{ text: string; type: string }>()
  const boot = useCallback(() => {
    setError('')
    api<{ user: User | null }>('/session')
      .then(({ user }) => {
        setActor(user?.id)
        setUser(user)
      })
      .catch((e) => setError(msg(e)))
  }, [])
  useEffect(() => {
    boot()
    const clear = () => {
      setActor()
      setUser(null)
      setNotice(undefined)
      document.documentElement.removeAttribute('data-theme')
      history.replaceState(null, '', location.pathname)
    }
    const back = (e: PageTransitionEvent) => {
      if (e.persisted) {
        clear()
        boot()
      }
    }
    const other = () => {
      clear()
      boot()
    }
    const alert = (e: Event) => setNotice((e as CustomEvent).detail)
    const reconnected = () => setNotice(undefined)
    window.addEventListener('online', reconnected)
    window.addEventListener('cb:expired', clear)
    window.addEventListener('cb:flash', alert)
    window.addEventListener('pageshow', back)
    channel?.addEventListener('message', other)
    return () => {
      window.removeEventListener('cb:expired', clear)
      window.removeEventListener('cb:flash', alert)
      window.removeEventListener('online', reconnected)
      window.removeEventListener('pageshow', back)
      channel?.removeEventListener('message', other)
    }
  }, [boot])
  useEffect(() => {
    if (!notice) return
    const id = setTimeout(() => setNotice(undefined), notice.type === 'error' ? 6000 : 3200)
    return () => clearTimeout(id)
  }, [notice])
  const signedIn = (user: User) => {
    setActor(user.id)
    history.replaceState(null, '', '#/today')
    setUser(user)
    channel?.postMessage('switch')
  }
  const logout = async () => {
    await post('/auth/logout')
    window.dispatchEvent(new Event('cb:expired'))
    channel?.postMessage('logout')
  }
  if (user === undefined) return <Load error={error} retry={boot} />
  return (
    <>
      {user ? (
        <Shell key={user.id} initial={user} logout={() => logout().catch(fail)} />
      ) : (
        <Auth onLogin={signedIn} />
      )}
      {notice && (
        <div role="status" className={'flash ' + notice.type}>
          {notice.type === 'ok' && <CheckCircle2 />}
          {notice.text}
          <button className="icon ghost" aria-label="隐藏消息" onClick={() => setNotice(undefined)}>
            <X />
          </button>
        </div>
      )}
    </>
  )
}

function Countdown({ end, offset }: { end: string; offset: number }) {
  const [now, set] = useState(Date.now())
  useEffect(() => {
    const timer = setInterval(() => set(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [])
  return (
    <span className="timer">
      <Clock3 />
      {period((new Date(end).getTime() - now - offset) / 1000)}
    </span>
  )
}

function Shell({ initial, logout }: { initial: User; logout: () => void }) {
  const [user, setUser] = useState(initial)
  // Ephemeral navigation only, discarded with this account's Shell on sign-out.
  const courseView = useRef<CourseView>({ q: '', chapter: '', filter: 'all' })
  const bankView = useRef<BankView | undefined>(undefined)
  const [reviewDrafts] = useState<SiteData['reviewDrafts']>(() => new Map())
  const [noteDrafts] = useState<SiteData['noteDrafts']>(() => new Map())
  useEffect(() => {
    const leave = (event: BeforeUnloadEvent) => {
      if (!reviewDrafts.size && !noteDrafts.size) return
      event.preventDefault()
      event.returnValue = true
    }
    window.addEventListener('beforeunload', leave)
    return () => window.removeEventListener('beforeunload', leave)
  }, [reviewDrafts, noteDrafts])
  const [lessonSaves] = useState(() => new Set<() => Promise<void>>())
  const [page, setPage] = useState(route)
  const [name, id, extra] = page
  const [rev, bump] = useState(0)
  const [activity, setActivity] = useState<Activity>()
  const [issue, setIssue] = useState('')
  const [menu, toggle] = useState(false)
  const [drawer, setDrawer] = useState(false)
  const [system, setSystem] = useState(matchMedia('(prefers-color-scheme:dark)').matches)
  const dark = user.prefs.theme === 'dark' || (user.prefs.theme !== 'light' && system)
  const reload = useCallback(() => bump((n) => n + 1), [])
  const guard = useRef<((saveView?: boolean) => Promise<void>) | null>(null)
  const requestSequence = useRef(0)
  const navigation = useRef<string[] | null>(null)
  const activityOffset = useRef(0)
  const runningContest = useRef<number | undefined>(undefined)
  const refreshActivity = useCallback(() => {
    const ticket = ++requestSequence.current
    api<Activity>('/activity')
      .then(async (value) => {
        if (ticket !== requestSequence.current) return
        const ended =
          runningContest.current && !value.contest && route()[0] === 'work'
            ? runningContest.current
            : undefined
        if (ended) {
          try {
            await guard.current?.(true)
          } catch (error) {
            fail(error)
            return
          }
          if (ticket !== requestSequence.current) return
          if (!navigation.current) {
            history.replaceState(null, '', '#/contest/' + ended)
            navigation.current = ['contest', String(ended)]
            flash('本场已结束。截止后的改动单独标记为赛后补存。', 'info')
          }
        }
        runningContest.current = value.contest?.id
        if (value.user !== initial.id) {
          window.dispatchEvent(new Event('cb:expired'))
          return
        }
        activityOffset.current = Date.parse(value.server) - Date.now()
        // Focus and timer checks may confirm the session, never remount a running lab.
        // A lab normalises its hash to the new workspace using replaceState.
        const fresh = navigation.current
        if (fresh) {
          navigation.current = null
          setPage(fresh)
        }
        setIssue('')
        setActivity((prev) =>
          prev &&
          prev.exam === value.exam &&
          prev.contest?.id === value.contest?.id &&
          prev.contest?.focus === value.contest?.focus
            ? prev
            : value,
        )
      })
      .catch((e) => {
        if (ticket === requestSequence.current) setIssue(msg(e))
      })
  }, [initial.id])
  const queue = useRef(Promise.resolve())
  const preferences = useCallback((fields: Partial<User>) => {
    const result = queue.current
      .catch(() => {})
      .then(async () => {
        const updated = await post<User>('/preferences', fields)
        setUser(updated)
      })
    queue.current = result
    return result
  }, [])
  const blocked = !!(activity?.exam || activity?.contest)
  const catalog = useData<Catalog>(activity && !blocked ? '/catalog' : null)
  const needsRoute =
    !['work', 'contest', 'notebook', 'memory', 'settings'].includes(name) &&
    !(name === 'admin' && user.staff)
  const dashboard = useData<Dashboard>(
    activity && !blocked && needsRoute
      ? name === 'review' || name === 'growth'
        ? '/dashboard'
        : '/dashboard?compact=1'
      : null,
    rev,
  )
  const prevLevel = useRef<number>(0)
  useEffect(() => {
    const level = dashboard.data?.growth.level
    if (
      level &&
      prevLevel.current &&
      level > prevLevel.current &&
      user.prefs.levelNotices !== false &&
      !blocked &&
      name !== 'work'
    )
      flash('升级了！当前等级 Lv. ' + level)
    if (level) prevLevel.current = level
  }, [dashboard.data])
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? 'dark' : 'light'
    document.documentElement.classList.toggle('reduced', !!user.prefs.reduceMotion)
  }, [dark, user.prefs.reduceMotion])
  useEffect(() => {
    const media = matchMedia('(prefers-color-scheme:dark)')
    const next = () => setSystem(media.matches)
    let nextVisit = 0
    const navigate = async (event: HashChangeEvent) => {
      const ticket = ++nextVisit
      try {
        await flushLessons(lessonSaves)
        if (guard.current) await guard.current()
      } catch (error) {
        if (ticket !== nextVisit) return
        history.replaceState(null, '', event.oldURL)
        fail(error)
        return
      }
      if (ticket !== nextVisit) return
      toggle(false)
      setDrawer(false)
      navigation.current = route()
      refreshActivity()
      reload()
      window.scrollTo(0, 0)
    }
    const hide = () => {
      toggle(false)
      setDrawer(false)
    }
    const flush = (event: Event) => {
      guard.current = (event as CustomEvent).detail
    }
    media.addEventListener('change', next)
    window.addEventListener('click', hide)
    window.addEventListener('hashchange', navigate)
    // Only a signal crosses tabs. Each recipient revalidates its own session on the server.
    const announce = () => {
      activityChannel?.postMessage('changed')
      refreshActivity()
    }
    activityChannel?.addEventListener('message', refreshActivity)
    window.addEventListener('cb:activity', announce)
    window.addEventListener('cb:refresh', reload)
    window.addEventListener('cb:guard', flush)
    window.addEventListener('focus', refreshActivity)
    const timer = setInterval(refreshActivity, 10000)
    refreshActivity()
    return () => {
      clearInterval(timer)
      media.removeEventListener('change', next)
      window.removeEventListener('click', hide)
      window.removeEventListener('hashchange', navigate)
      activityChannel?.removeEventListener('message', refreshActivity)
      window.removeEventListener('cb:activity', announce)
      window.removeEventListener('cb:refresh', reload)
      window.removeEventListener('cb:guard', flush)
      window.removeEventListener('focus', refreshActivity)
    }
  }, [refreshActivity, reload, lessonSaves])
  useEffect(() => {
    const exam = activity?.exam,
      race = activity?.contest
    if (exam && (name !== 'work' || id !== exam)) work(exam)
    else if (race && name !== 'contest' && (name !== 'work' || !race.problems.includes(id)))
      go('contest', race.id)
    document.title = (nav.find((n) => n[0] === name)?.[1] || '训练') + ' · CodeBench'
  }, [activity, name, id])
  if (!activity || (!blocked && !catalog.data))
    return (
      <Load
        error={issue || catalog.error}
        retry={() => {
          refreshActivity()
          catalog.refresh()
        }}
      />
    )
  const editor = name === 'work' && !!id
  const contest = activity.contest
  const active =
    name === 'growth'
      ? 'map'
      : name === 'lesson'
        ? 'courses'
        : name === 'contest'
          ? 'work'
          : name === 'notebook'
            ? 'review'
            : name
  const changePage = (dest: string) => {
    if (
      dest === 'exit' &&
      (reviewDrafts.size || noteDrafts.size) &&
      !confirm('还有笔记或复盘暂存在这个标签页，退出会丢失未保存的内容。仍要退出吗？')
    )
      return
    const run = () => (dest === 'exit' ? logout() : go(dest))
    if (guard.current || lessonSaves.size)
      flushLessons(lessonSaves)
        .then(() => guard.current?.(true))
        .then(run)
        .catch((e) => {
          if (dest === 'exit' && confirm('改动尚未同步。确认退出并放弃本页未保存的内容？')) logout()
          else fail(e)
        })
    else run()
  }
  const context = {
    user,
    courseView,
    bankView,
    reviewDrafts,
    noteDrafts,
    lessonSaves,
    activity,
    dark,
    catalog: catalog.data || blankCatalog,
    dashboard: dashboard.data,
    preferences,
    reload,
    logout,
  }
  function render(): ReactNode {
    if (activity?.exam && (!editor || id !== activity.exam)) return <Load />
    if (contest && name !== 'contest' && (!editor || !contest.problems.includes(id))) return <Load />
    if (name === 'work')
      return id ? (
        <Workbench
          key={(contest?.id || activity?.exam || 'regular') + '-' + id + '-' + (extra || '')}
          id={id}
          extra={extra}
        />
      ) : (
        <Desk />
      )
    if (name === 'contest') return <ContestPage key={id || 'create'} id={id} />
    if (name === 'memory') return <MemoryPage />
    if (name === 'settings') return <SettingsPage section={id} />
    if (name === 'admin' && user.staff) return <AdminPage section={id} />
    if (name === 'notebook') return <NotebookPage />
    if (!dashboard.data) return <Load error={dashboard.error} retry={dashboard.refresh} />
    if (name === 'bank') return <BankPage key={id || 'browse'} query={id} />
    if (name === 'lesson') return <Reader key={id} id={id} focus={extra} />
    if (name === 'courses') return <Courses query={id} />
    if (name === 'map') return <SkillMap initial={id} />
    if (name === 'growth') return <GrowthPage />
    if (name === 'review') return <Review initial={id} />
    return <Today />
  }
  return (
    <Site.Provider value={context}>
      <header className={'mast' + (editor ? ' compact' : '')}>
        <div className="mast-inner">
          <button
            className="ghost logo"
            onClick={() => changePage(contest ? 'contest/' + contest.id : 'today')}
            aria-label="CodeBench 首页"
          >
            <Brand />
          </button>
          {!blocked ? (
            <>
              <button
                className="icon ghost drawer-button"
                aria-label="主导航"
                onClick={(e) => {
                  e.stopPropagation()
                  setDrawer(!drawer)
                }}
              >
                <Menu />
              </button>
              <nav className={drawer ? 'open' : ''}>
                {nav.map(([key, label, Icon]) => (
                  <button
                    key={key}
                    className={active === key ? 'active' : ''}
                    onClick={() => changePage(key)}
                  >
                    <Icon />
                    {label}
                  </button>
                ))}
              </nav>
            </>
          ) : (
            <div className="row restricted">
              {contest ? (
                <>
                  <button onClick={() => changePage('contest/' + contest.id)}>
                    <Trophy />
                    {contest.name}
                  </button>
                  <Countdown end={contest.ends} offset={activityOffset.current} />
                </>
              ) : (
                <span>
                  <ShieldCheck /> 独立检测
                </span>
              )}
            </div>
          )}
          <div className="push row account">
            {!editor && !blocked && (
              <button
                className="icon ghost"
                title="限时模拟"
                aria-label="限时模拟"
                onClick={() => changePage('contest')}
              >
                <Trophy />
              </button>
            )}
            <button
              aria-label={dark ? '切换浅色' : '切换深色'}
              title={dark ? '切换浅色' : '切换深色'}
              className="icon ghost"
              onClick={() => preferences({ prefs: { theme: dark ? 'light' : 'dark' } }).catch(fail)}
            >
              {dark ? <Sun /> : <Moon />}
            </button>
            <button
              className="ghost person"
              aria-label="个人菜单"
              aria-expanded={menu}
              onClick={(e) => {
                e.stopPropagation()
                toggle(!menu)
              }}
            >
              <span className="avatar">{user.username[0].toUpperCase()}</span>
              <span>{user.username}</span>
              <ChevronDown />
            </button>
            {menu && (
              <div className="pop account-pop">
                <div className="row menu-head">
                  <CircleUserRound />
                  {user.username}
                </div>
                {!blocked && (
                  <>
                    <button onClick={() => changePage('growth')}>
                      <ChartNoAxesCombined />
                      我的成长
                    </button>
                    <button onClick={() => changePage('memory')}>
                      <Brain />
                      长期记忆
                    </button>
                    <button onClick={() => changePage('settings')}>
                      <Settings />
                      个人设置
                    </button>
                    {user.staff && (
                      <button onClick={() => changePage('admin')}>
                        <ShieldCheck />
                        管理中心
                      </button>
                    )}
                  </>
                )}
                <button onClick={() => changePage('exit')}>
                  <LogOut />
                  退出登录
                </button>
              </div>
            )}
          </div>
        </div>
      </header>
      <main className={editor ? 'desk-root' : 'page ' + name + '-page'}>
        <Suspense fallback={<Load />}>{render()}</Suspense>
      </main>
    </Site.Provider>
  )
}
createRoot(document.getElementById('root')!).render(<App />)
