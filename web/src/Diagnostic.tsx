import { useEffect, useState } from 'react'
import { ArrowLeft, ArrowRight, Lightbulb } from 'lucide-react'
import { post } from './api'
import { fail, Load, msg, work } from './ui'
import { launch, useSite } from './site'

type DiagnosticData = {
  title: string
  skill: string
  question: string
  options: string[]
  alternate: string
  ref?: string
  correct?: boolean
  reason?: string
}
export function Diagnostic({ cause, attempt }: { cause: string; attempt?: number }) {
  const { dashboard, reload } = useSite()
  const [data, set] = useState<DiagnosticData>(),
    [error, issue] = useState('')
  const [alternate, toggle] = useState(false),
    [choice, select] = useState<number>()
  useEffect(() => {
    let current = true
    post<DiagnosticData>('/diagnose', { cause, attempt })
      .then((res) => {
        if (current) set(res)
      })
      .catch((e) => current && issue(msg(e)))
    return () => {
      current = false
    }
  }, [cause, attempt])
  async function check(answer: number) {
    const result = await post<DiagnosticData>('/diagnose', { cause, attempt, answer })
    set(result)
    select(answer)
    reload()
  }
  if (!data) return <Load error={error} />
  const follow = dashboard?.tasks.find((t) => t.kind === 'check' && t.evidence === attempt)
  return (
    <section className="question diagnostic stack" style={{ marginBottom: 25 }}>
      <div className="row accent">
        <Lightbulb />
        <strong>短诊断 · {data.title}</strong>
      </div>
      <p>{data.question}</p>
      {data.options.map((option, i) => (
        <button
          key={i}
          aria-pressed={choice === i}
          disabled={!!data.correct}
          onClick={() => check(i).catch(fail)}
        >
          <span>{String.fromCharCode(65 + i)}</span>
          {option}
        </button>
      ))}
      {data.reason && (
        <p role="status" className={data.correct ? 'accent' : 'danger'}>
          {data.correct ? '回答正确。' : '再检查一次。'}
          {data.reason}
        </p>
      )}
      {alternate && <p className="predict">{data.alternate}</p>}
      <div className="row wrap">
        {data.ref && (
          <button onClick={() => work(data.ref!)}>
            <ArrowLeft />
            回原题
          </button>
        )}
        <button className="link" onClick={() => toggle(!alternate)}>
          {alternate ? '收起' : '换个讲法'}
        </button>
        {data.correct && follow && (
          <button className="primary push" onClick={() => launch(follow).catch(fail)}>
            换个情境验证
            <ArrowRight />
          </button>
        )}
      </div>
    </section>
  )
}
