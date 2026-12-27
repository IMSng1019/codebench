import { Bot, MessageSquareText, RotateCcw } from 'lucide-react'
import { useRef } from 'react'
import { Markdown } from '../ui'
import { CopyText, dateTime, Issue } from './common'
import { AdviceList, Capture, Changes, Examples, ReviewCard, type ActionProps } from './ReplyActions'
import { hints, levels, modes, steps, type Mode, type TeacherProps, type Turn } from './types'

export type Ask = (
  mode: Mode,
  question: string,
  context?: string,
  hint?: number,
  sourceTurn?: number,
) => void

function References({ text, host, turn }: { text: string; host: TeacherProps; turn: Turn }) {
  const refs = Array.from(
    new Set(text.match(/\[(?:行[:：][^\]\n]{1,200}[:：]\d{1,7}|样例[:：]\d{1,5})\]/g) || []),
  )
  if (!refs.length) return null
  return (
    <div className="ai-line">
      {refs.slice(0, 30).map((tag) => {
        const [type, file, n] = tag.slice(1, -1).split(/[:：]/)
        if (type === '行' && turn.paths.includes(file) && host.onJump && Number(n) > 0) {
          return (
            <button key={tag} onClick={() => host.onJump?.(file, Number(n))}>
              {file} · 第 {n} 行
            </button>
          )
        }
        if (type === '样例' && host.onCaseJump && Number(file) > 0) {
          const sample = host.materials?.find(
            (entry) => entry.kind === 'statement' && entry.label.replace(/\s/g, '') === '样例' + file,
          )
          if (sample)
            return (
              <button key={tag} onClick={() => host.onCaseJump?.(sample.label)}>
                回看{sample.label}
              </button>
            )
        }
        return null
      })}
    </div>
  )
}

function AnswerText({ text, turn, host }: { text: string; host: TeacherProps; turn: Turn }) {
  const blocks = text.split(/(^```[^\n]*\n[\s\S]*?^```[ \t]*\r?$)/gm)
  return (
    <div className="ai-prose">
      {blocks.map((block, i) => {
        if (!block.trim()) return null
        if (i % 2 === 0)
          return block.length > 24000 ? (
            <p className="ai-preline" key={i}>
              {block}
            </p>
          ) : (
            <Markdown
              key={i}
              text={block
                .replace(/\[行[:：]([^\]\n:：]+)[:：](\d+)\]/g, '$1 第 $2 行')
                .replace(/\[样例[:：](\d+)\]/g, '样例 $1')}
              allowImages={false}
            />
          )
        const language = block.slice(3, block.indexOf('\n')).trim()
        const code = block.slice(block.indexOf('\n') + 1, block.lastIndexOf('```')).replace(/\r?\n$/, '')
        return (
          <details key={i} className="ai-code" open={code.split('\n').length < 6}>
            <summary>展开代码或推演 {language}</summary>
            <pre>{code}</pre>
            <CopyText text={code} label="复制选段" />
          </details>
        )
      })}
      <References text={text} host={host} turn={turn} />
    </div>
  )
}

export function Reply(
  props: ActionProps & { thread: number; ask: Ask; lesson?: { id: string; title: string } },
) {
  const { thread, turn, host, ask, lesson } = props
  const article = useRef<HTMLElement>(null)
  const sections = useRef<(HTMLDetailsElement | null)[]>([])
  const finished = turn.status === 'done'
  const paused = ['cancelled', 'timeout', 'network', 'interrupted', 'clipped'].includes(turn.status)
  function jump(index: number) {
    const target = sections.current[index]
    if (target) {
      target.open = true
      target.scrollIntoView({ block: 'start' })
    }
  }
  return (
    <article ref={article} className="ai-pair">
      <div className="ai-prompt">
        <span>
          {modes[turn.mode]}
          {turn.mode === 'hint' && ' · ' + hints[turn.hint - 1]} · {dateTime(turn.created)}
        </span>
        <p>{turn.question}</p>
      </div>
      <div className="ai-between ai-reply-title">
        <strong>
          <Bot size={17} /> AI 老师
        </strong>
        <small>{turn.model}</small>
      </div>
      <div className="ai-line">
        <span className="ai-badge">
          {turn.status === 'imported' ? '仅供回看' : levels[turn.level] || '未分类'}
        </span>
        {turn.tokens !== null && (
          <small>
            {turn.estimated ? '估算' : '实计'} {turn.tokens.toLocaleString()} token
          </small>
        )}
        {turn.version && <small>快照 v{turn.version}</small>}
      </div>
      {turn.labels.length > 0 && (
        <details>
          <summary>引用了哪些材料 · {turn.labels.length}</summary>
          <ul>
            {turn.labels.map((entry, i) => (
              <li key={i}>
                {entry.label}
                {entry.version && ' · v' + entry.version}
              </li>
            ))}
          </ul>
          {!turn.reusable && <small>这轮回答不会再次发给模型。</small>}
        </details>
      )}
      {turn.answer && <small>模型讲解仅供学习，新增的示例、预期和修改建议均待验证。</small>}
      {turn.steps.length === 5 ? (
        <div className="ai-five">
          <div className="ai-line" aria-label="五步讲题导航">
            {['分析', '修改', '正解', '推导', '练习'].map((name, i) => (
              <button key={name} onClick={() => jump(i)}>
                {i + 1} {name}
              </button>
            ))}
          </div>
          {turn.steps.map((body, index) => (
            <details
              key={index}
              ref={(el) => {
                sections.current[index] = el
              }}
              open
            >
              <summary>
                <span>{index + 1}</span>
                {steps[index]}
              </summary>
              {body && <AnswerText text={body} turn={turn} host={host} />}
              {index === 1 && (
                <>
                  <Changes {...props} />
                  <Examples {...props} />
                </>
              )}
              {index === 3 && lesson && host.onLesson && (
                <button onClick={() => host.onLesson?.(lesson.id)}>回到课程 · {lesson.title}</button>
              )}
              {index === 4 && <AdviceList {...props} />}
              {body && (
                <div className="ai-line">
                  {turn.reusable && (
                    <button
                      onClick={() =>
                        ask('rephrase', '请再讲讲第 ' + (index + 1) + ' 步，', body, 1, turn.id)
                      }
                    >
                      <MessageSquareText size={14} />
                      追问这一步
                    </button>
                  )}
                  <CopyText text={body} label="复制本段" />
                </div>
              )}
            </details>
          ))}
        </div>
      ) : (
        <>
          {turn.answer && <AnswerText text={turn.answer} turn={turn} host={host} />}
          {turn.mode === 'full' && finished && (
            <small>这次回复未完整分成五步。可继续追问需要补充的部分。</small>
          )}
          <Changes {...props} />
          <Examples {...props} />
          {turn.mode === 'full' && turn.recommendations.length > 0 && <AdviceList {...props} />}
        </>
      )}
      <Issue message={turn.error} />
      {turn.status === 'running' && <small>正在生成。请稍后重新读取本会话。</small>}
      <div className="ai-line">
        {turn.status !== 'running' && turn.status !== 'imported' && (
          <>
            {turn.mode === 'hint' && turn.hint < 3 && finished && (
              <button
                className="primary"
                onClick={() => ask('hint', '请只给下一级提示。', undefined, turn.hint + 1)}
              >
                下一层 · {hints[turn.hint]}
              </button>
            )}
            {paused && turn.answer && turn.reusable && (
              <button onClick={() => ask(turn.mode, '请从中断处继续。', turn.answer, turn.hint, turn.id)}>
                接着讲
              </button>
            )}
            <button onClick={() => ask(turn.mode, turn.question, undefined, turn.hint)}>
              <RotateCcw size={14} />
              重新生成
            </button>
            {finished && (
              <button onClick={() => ask('debug', '请带着这次自测结果继续查错。')}>带结果继续改</button>
            )}
          </>
        )}
        {turn.answer && <CopyText text={turn.answer} label="复制回答" />}
      </div>
      {finished && (
        <>
          <Capture {...props} thread={thread} article={article} />
          <ReviewCard {...props} />
        </>
      )}
    </article>
  )
}
