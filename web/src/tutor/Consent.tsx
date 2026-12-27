import { ChevronLeft, FileText, ShieldCheck } from 'lucide-react'
import { toggle } from './common'
import { modes, type Material, type Mode, type Options, type Preview, type Selection } from './types'

export function initialSelection(): Selection {
  return {
    language: true,
    useHistory: true,
    useSummary: true,
    useLesson: true,
    useSkills: false,
    useCandidates: true,
    suspendMemory: false,
    files: [],
    memoryIds: [],
    materials: [],
  }
}

export function sameMaterial(left: Material, right: Material) {
  return (
    left.kind === right.kind &&
    left.label === right.label &&
    left.runId === right.runId &&
    left.ordinal === right.ordinal &&
    left.sourceTurn === right.sourceTurn
  )
}

export function identifyMaterials(items: Material[]) {
  const counts = new Map<string, number>()
  return items.map((row) => {
    const identity = JSON.stringify([row.kind, row.label, row.runId, row.sourceTurn])
    const previous = counts.get(identity) || 0
    counts.set(identity, previous + 1)
    return previous ? { ...row, ordinal: previous } : row
  })
}
export function attachmentCount(choice: Selection) {
  return (
    choice.files.length + choice.memoryIds.length + choice.materials.length + (choice.useSkills ? 1 : 0)
  )
}

function Check({
  title,
  checked,
  change,
  description,
  editable,
}: {
  title: string
  checked: boolean
  change: () => void
  description?: string
  editable?: (value: string) => void
}) {
  return (
    <div className="ai-choice">
      <label className="ai-check">
        <input type="checkbox" checked={checked} onChange={change} />
        {title}
      </label>
      {description !== undefined && (
        <details>
          <summary>{editable ? '查看 / 精简' : '查看内容'}</summary>
          {editable ? (
            <textarea
              aria-label={'编辑' + title}
              rows={5}
              value={description}
              onChange={(e) => editable(e.target.value)}
            />
          ) : (
            <pre>{description}</pre>
          )}
        </details>
      )}
    </div>
  )
}

export function Materials({
  options,
  choice,
  change,
  mode,
  available,
  dirty,
  summary,
  close,
  preview,
  disabled,
  forget,
}: {
  options: Options
  choice: Selection
  change: (value: Selection) => void
  mode: Mode
  available: Material[]
  dirty: boolean
  summary: string
  close: () => void
  preview: () => void
  disabled: boolean
  forget?: () => void
}) {
  function update(delta: Partial<Selection>) {
    change({ ...choice, ...delta })
  }
  const allMemorySelected = choice.memoryIds.length === options.memories.length
  return (
    <section className="ai-form" aria-label="本轮材料">
      <div className="ai-between">
        <button onClick={close}>
          <ChevronLeft size={14} />
          返回
        </button>
        <strong>本轮材料</strong>
        <button
          onClick={() =>
            change({
              ...initialSelection(),
              language: false,
              useSummary: false,
              useHistory: false,
              useCandidates: false,
              useLesson: false,
            })
          }
        >
          仅发问题
        </button>
      </div>
      <small>本页选择只为下一轮预览做准备。最终确认前不会向服务商发送内容。</small>
      {dirty && <p className="ai-note">当前修改尚未同步。请先保存，确保选择的是最新版本。</p>}
      {options.language && (
        <fieldset>
          <legend>代码快照 · v{options.version}</legend>
          <Check
            title={options.language}
            checked={choice.language}
            change={() => update({ language: !choice.language })}
          />
          {Object.entries(options.files).map(([path, content]) => (
            <Check
              key={path}
              title={path}
              checked={choice.files.includes(path)}
              description={content}
              change={() => update({ files: toggle(choice.files, path) })}
            />
          ))}
          <small>整份源码默认不发送。只想问几行时，先选中代码再附上片段。</small>
        </fieldset>
      )}
      {available.length > 0 && (
        <fieldset>
          <legend>题面、选段与测试</legend>
          {available.map((item, index) => {
            const selected = choice.materials.find((row) => sameMaterial(row, item))
            const remaining = choice.materials.filter((row) => !sameMaterial(row, item))
            return (
              <Check
                key={item.label + index}
                title={item.label}
                checked={!!selected}
                description={(selected || item).text}
                change={() => update({ materials: selected ? remaining : [...remaining, item] })}
                editable={
                  selected
                    ? (value) =>
                        update({
                          materials: choice.materials.map((row) =>
                            row === selected ? { ...row, text: value } : row,
                          ),
                        })
                    : undefined
                }
              />
            )
          })}
          <small>仅勾选你有权提供给模型的资料。可展开已勾选的材料，删掉不相关内容。</small>
        </fieldset>
      )}
      <fieldset>
        <legend>本题上下文</legend>
        <Check
          title="延续同一会话中仍获授权的回答"
          checked={choice.useHistory}
          change={() => update({ useHistory: !choice.useHistory })}
        />
        {choice.useHistory && summary && (
          <Check
            title="我确认的会话摘要"
            checked={choice.useSummary}
            description={summary}
            change={() => update({ useSummary: !choice.useSummary })}
          />
        )}
        {options.lesson && !['term', 'meaning', 'hint', 'quiz'].includes(mode) && (
          <Check
            title={'课程摘录 · ' + options.lesson.title}
            checked={choice.useLesson}
            description={options.lesson.text}
            change={() => update({ useLesson: !choice.useLesson })}
          />
        )}
        {!['term', 'meaning', 'hint', 'quiz'].includes(mode) && (
          <Check
            title="经本站核对的后续练习清单"
            checked={choice.useCandidates}
            change={() => update({ useCandidates: !choice.useCandidates })}
          />
        )}
        {options.skills && (
          <Check
            title="目标、可用时间与技能证据"
            checked={choice.useSkills}
            description={options.skills}
            change={() => update({ useSkills: !choice.useSkills })}
          />
        )}
      </fieldset>
      <fieldset>
        <legend>长期记忆</legend>
        {options.memoryEnabled && (
          <Check
            title="本轮暂不使用或保存记忆"
            checked={choice.suspendMemory}
            change={() => update({ suspendMemory: !choice.suspendMemory, memoryIds: [] })}
          />
        )}
        {!choice.suspendMemory && options.memories.length > 0 && (
          <button
            onClick={() =>
              update({ memoryIds: allMemorySelected ? [] : options.memories.map((m) => m.id) })
            }
          >
            {allMemorySelected ? '本次不用记忆' : '选中这些记忆'}
          </button>
        )}
        {!choice.suspendMemory &&
          options.memories.map((m) => (
            <Check
              key={m.id}
              title={'#' + m.id + ' · ' + m.text}
              checked={choice.memoryIds.includes(m.id)}
              description={
                '本站依据，不附带外发\n' +
                m.source +
                (m.evidence.length ? '\n来自 ' + m.evidence.join('、') : '')
              }
              change={() => update({ memoryIds: toggle(choice.memoryIds, m.id) })}
            />
          ))}
        {!options.memories.length && (
          <small>{options.memoryEnabled ? '当前没有相关记忆。' : '你已关闭长期记忆。'}</small>
        )}
      </fieldset>
      {forget && (
        <button className="ai-danger" onClick={forget}>
          清除附件与旧上下文授权
        </button>
      )}
      <div className="ai-between">
        <small>勾选材料本身不会自动生成记忆。</small>
        <button className="primary" disabled={disabled} onClick={preview}>
          <FileText size={15} />
          预览发送内容
        </button>
      </div>
    </section>
  )
}

export function Confirmation({
  data,
  submit,
  back,
  disabled,
}: {
  data: Preview
  submit: () => void
  back: () => void
  disabled: boolean
}) {
  return (
    <section className="ai-form ai-confirm" aria-label="预览发送内容">
      <div className="ai-between">
        <button onClick={back}>
          <ChevronLeft size={14} />
          修改材料
        </button>
        <strong>
          <ShieldCheck size={16} /> 发送前核对
        </strong>
      </div>
      <div className="ai-note">
        <strong>
          {data.model.provider} · {data.model.name}
        </strong>
        <p>
          {modes[data.mode]} · 本次预留约 {data.budget.toLocaleString()} token，含最多{' '}
          {data.model.output.toLocaleString()} token 输出。
        </p>
      </div>
      <div>
        <strong>我的问题</strong>
        <p className="ai-preline">{data.question}</p>
      </div>
      <div className="ai-docs">
        {data.materials.map((item, i) => (
          <details key={i}>
            <summary>
              {item.label} · {item.text.length.toLocaleString()} 字符
            </summary>
            <pre>{item.text}</pre>
          </details>
        ))}
        {data.history.length > 0 && (
          <details>
            <summary>同一会话 · {data.history.length / 2} 轮</summary>
            {data.history.map((entry, i) => (
              <div key={i}>
                <strong>{entry.role === 'assistant' ? '老师' : '我'}</strong>
                <pre>{entry.content}</pre>
              </div>
            ))}
          </details>
        )}
        <details>
          <summary>本站教学指令</summary>
          <pre>{data.instructions}</pre>
        </details>
      </div>
      {data.skipped > 0 && (
        <small>因材料授权或窗口限制，已跳过 {data.skipped} 轮历史。可在会话中确认精简摘要。</small>
      )}
      <small>
        只向所选模型服务商发送上列内容。请确认有权外发。已发出的数据由服务商按其政策处理，本站无法撤回。
      </small>
      <button className="primary" disabled={disabled} onClick={submit}>
        确认发送
      </button>
    </section>
  )
}
