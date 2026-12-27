import { useState, type FormEvent } from 'react'
import { ArrowRight, Eye, EyeOff, KeyRound, LockKeyhole, Ticket, UserRound } from 'lucide-react'
import { post } from './api'
import { Banner, Brand, msg } from './ui'
import type { User } from './types'

export function Contours({ compact = false }: { compact?: boolean }) {
  return (
    <svg
      className="terrain"
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 500 360"
      fill="none"
      aria-hidden="true"
    >
      <defs>
        <pattern id="dots" patternUnits="userSpaceOnUse" width="22" height="22">
          <circle cx="6" cy="6" r="1" fill="#d6ffdb" opacity=".34" />
        </pattern>
        <linearGradient id="line" x1="0" y1="0" x2="1" y2=".5">
          <stop stopColor="#92e8c5" stopOpacity="0" />
          <stop offset=".48" stopColor="#a4ebce" />
          <stop offset="1" stopColor="#a4ebce" stopOpacity=".22" />
        </linearGradient>
      </defs>
      <path fill="url(#dots)" d="M0 0h500v360H0z" />
      <g stroke="url(#line)" strokeWidth="1.1">
        {Array.from({ length: 26 }, (_, i) => (
          <path
            key={i}
            opacity={0.13 + i * 0.014}
            d={
              'M-140 ' +
              (305 + i * 4) +
              ' C' +
              (50 + i * 5) +
              ' ' +
              (385 - i * 10) +
              ' 103 ' +
              (40 + i * 6) +
              ' 238 ' +
              (126 + i * 4) +
              ' S410 ' +
              (20 + i * 7) +
              ' 565 ' +
              (34 + i * 5)
            }
          />
        ))}
      </g>
      <g stroke="#B4EACE" strokeOpacity=".58" strokeWidth="1.5" strokeDasharray="4 6">
        <path d="M55 264 157 159 264 201 359 104 453 152" />
        <path d="M157 159 238 64 359 104M264 201l61 76 128-125" />
      </g>
      <path d="M55 264 157 159 264 201 359 104" stroke="#D3FCB0" strokeWidth="2.7" />
      {[
        [55, 264],
        [157, 159],
        [264, 201],
        [359, 104],
        [453, 152],
        [238, 64],
        [325, 277],
      ].map(([x, y], i) => (
        <g key={x} transform={'translate(' + x + ' ' + y + ')'}>
          {i === 3 && (
            <>
              <circle r="28" fill="#D3FCB0" opacity=".1" />
              <circle r="21" stroke="#D3FCB0" opacity=".7" />
            </>
          )}
          <circle
            r={i === 3 ? 11 : 6.2}
            fill={i < 4 ? '#D3FCB0' : '#205f55'}
            stroke={i < 4 ? '#123d37' : '#85b9a5'}
            strokeWidth="2.8"
          />
        </g>
      ))}
      {!compact && (
        <g fontFamily="Consolas,monospace" fontSize="14" fill="#daffdf" opacity=".8">
          <text x="125" y="139">
            O(n)
          </text>
          <text x="335" y="63">
            O(log n)
          </text>
          <text x="34" y="296">
            O(n²)
          </text>
        </g>
      )}
    </svg>
  )
}

export function Auth({ onLogin }: { onLogin: (user: User) => void }) {
  const [mode, setMode] = useState<'login' | 'join' | 'reset'>('login')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [show, setShow] = useState(false)
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const fields = Object.fromEntries(new FormData(e.currentTarget))
    setBusy(true)
    setError('')
    try {
      const result = await post<{ user: User }>(mode === 'login' ? '/auth/login' : '/auth/redeem', {
        ...fields,
        mode,
      })
      onLogin(result.user)
    } catch (e) {
      setError(msg(e))
    } finally {
      setBusy(false)
    }
  }
  function switchTo(next: typeof mode) {
    setMode(next)
    setShow(false)
    setError('')
  }
  return (
    <main className="sign-in">
      <section className="sign-art">
        <Brand />
        <div className="sign-message">
          <div className="mono-cap">ALGORITHM WORKSPACE</div>
          <h1>
            从一道题开始，
            <br />
            学会一类问题。
          </h1>
          <p>
            在同一个工作台里学算法、写代码、验证思路。
            <br />
            下次回来，接着上次的进度练。
          </p>
        </div>
        <Contours />
        <span className="sign-caption">
          <LockKeyhole size={14} /> 私人学习空间 · 仅限邀请加入
        </span>
      </section>
      <section className="sign-right">
        <form key={mode} onSubmit={submit} className="sign-form stack">
          <div className="mobile-brand">
            <Brand />
          </div>
          <div>
            <h1>{mode === 'login' ? '欢迎回来' : mode === 'join' ? '加入 CodeBench' : '重置密码'}</h1>
            <p className="muted">
              {mode === 'login'
                ? '登录后继续你的算法训练。'
                : mode === 'join'
                  ? '请输入管理员发给你的一次性邀请码。'
                  : '请使用管理员签发的限时重置码。'}
            </p>
          </div>
          {mode !== 'login' && (
            <label>
              {mode === 'reset' ? '重置码' : '邀请码'}
              <span className="input-line">
                <Ticket />
                <input type="password" autoComplete="off" name="token" maxLength={100} required />
              </span>
            </label>
          )}
          {mode !== 'reset' && (
            <label htmlFor="username">
              用户名
              <span className="input-line">
                <UserRound />
                <input
                  id="username"
                  name="username"
                  placeholder="输入站内用户名"
                  autoComplete="username"
                  maxLength={48}
                  required
                />
              </span>
            </label>
          )}
          <label htmlFor="password">
            {mode === 'reset' ? '设置新密码' : '密码'}
            <span className="input-line">
              <KeyRound />
              <input
                type={show ? 'text' : 'password'}
                placeholder={mode === 'login' ? '输入密码' : '至少 12 个字符'}
                id="password"
                name="password"
                required
                maxLength={256}
                autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
              />
              <button
                type="button"
                className="icon ghost"
                aria-label={show ? '隐藏密码' : '显示密码'}
                onClick={() => setShow(!show)}
              >
                {show ? <EyeOff /> : <Eye />}
              </button>
            </span>
          </label>
          {error && <Banner>{error}</Banner>}
          <button className="primary large" disabled={busy}>
            {busy ? '请稍候…' : mode === 'login' ? '登录' : mode === 'join' ? '创建账号' : '重置并登录'}
            <ArrowRight />
          </button>
          <div className="between">
            {mode === 'login' ? (
              <>
                <button type="button" className="link" onClick={() => switchTo('join')}>
                  有邀请码，创建账号
                </button>
                <button type="button" className="text" onClick={() => switchTo('reset')}>
                  忘记密码
                </button>
              </>
            ) : (
              <button type="button" className="link" onClick={() => switchTo('login')}>
                返回登录
              </button>
            )}
          </div>
        </form>
      </section>
    </main>
  )
}
