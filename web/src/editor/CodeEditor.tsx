import { useEffect, useLayoutEffect, useRef, type RefObject } from 'react'
import * as monaco from 'monaco-editor/editor'
import 'monaco-editor/languages/definitions/cpp/register'
import 'monaco-editor/languages/definitions/python/register'
import 'monaco-editor/languages/definitions/markdown/register'
import 'monaco-editor/features/register.all'
import EditorWorker from 'monaco-editor/editor/editor.worker.js?worker'
import { useSite } from '../site'
import type { View } from '../types'

;(self as typeof self & { MonacoEnvironment: monaco.Environment }).MonacoEnvironment = {
  getWorker: () => new EditorWorker(),
}
function grammar(file: string) {
  if (/\.(cpp|cxx|cc|h|hh|hpp|hxx)$/.test(file)) return 'cpp'
  if (file.endsWith('.py')) return 'python'
  if (file.endsWith('.md')) return 'markdown'
  return 'plaintext'
}
export type EditorCommands = {
  jump: (line: number, column?: number) => void
  insert: (code: string) => void
  find: () => void
  selected: () => string
}
export interface EditorProps {
  path: string
  files: Record<string, string>
  workspace: number
  font: number
  commands: RefObject<EditorCommands | null>
  view: RefObject<View>
  onChange: (name: string, body: string) => void
  onCursor: (line: number, column: number) => void
  onRun: () => void
  onSave: () => void
  onAsk?: () => void
}
export default function CodeEditor(props: EditorProps) {
  const { user, dark } = useSite()
  const el = useRef<HTMLDivElement>(null)
  const instance = useRef<monaco.editor.IStandaloneCodeEditor | null>(null)
  const store = useRef(new Map<string, monaco.editor.ITextModel>())
  const latest = useRef(props)
  latest.current = props
  const mute = useRef(false)
  const current = useRef('')
  const updatePosition = () => {
    const editor = instance.current,
      pos = editor?.getPosition()
    if (!editor || !pos || !current.current || mute.current) return
    const view = latest.current.view.current
    ;(view.positions ??= {})[current.current] = {
      line: pos.lineNumber,
      column: pos.column,
      scroll: Math.max(0, Math.round(editor.getScrollTop())),
      left: Math.max(0, Math.round(editor.getScrollLeft())),
    }
    latest.current.onCursor(pos.lineNumber, pos.column)
  }
  useLayoutEffect(() => {
    const node = el.current!
    const editor = monaco.editor.create(node, {
      model: null,
      theme: dark ? 'vs-dark' : 'vs',
      fontSize: props.font,
      lineHeight: Math.round(props.font * 1.6),
      fontFamily: '"Cascadia Code",Consolas,"SFMono-Regular",monospace',
      fontLigatures: false,
      autoClosingBrackets: 'always',
      autoClosingQuotes: 'always',
      automaticLayout: true,
      links: false,
      minimap: { enabled: false },
      renderLineHighlight: 'line',
      scrollBeyondLastLine: false,
      wordBasedSuggestions: 'currentDocument',
      padding: { top: 12, bottom: 10 },
      tabSize: user.prefs.indent || 4,
      scrollBeyondLastColumn: 3,
      unicodeHighlight: { ambiguousCharacters: false, invisibleCharacters: true, nonBasicASCII: false },
      stickyScroll: { enabled: false },
      scrollbar: { verticalScrollbarSize: 10, horizontalScrollbarSize: 8 },
      glyphMargin: false,
      overviewRulerBorder: false,
      lineNumbersMinChars: 3,
      folding: true,
      contextmenu: true,
      accessibilitySupport: 'auto',
      ariaLabel: '代码编辑器',
      readOnly: false,
    })
    instance.current = editor
    const listeners = [
      editor.onDidChangeModelContent(() => {
        if (!mute.current && current.current) latest.current.onChange(current.current, editor.getValue())
      }),
      editor.onDidChangeCursorPosition(updatePosition),
      editor.onDidScrollChange(updatePosition),
    ]
    editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.Enter, () => latest.current.onRun())
    editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyCode.KeyS, () => latest.current.onSave())
    editor.addCommand(monaco.KeyMod.CtrlCmd | monaco.KeyMod.Shift | monaco.KeyCode.KeyI, () =>
      latest.current.onAsk?.(),
    )
    const ref = props.commands
    ref.current = {
      jump(line, column = 1) {
        const lineNumber = Math.max(1, Math.min(editor.getModel()?.getLineCount() || 1, line))
        editor.setPosition({ lineNumber, column })
        editor.revealLineInCenter(lineNumber)
        editor.focus()
      },
      insert(code) {
        const range = editor.getSelection()
        if (range) {
          editor.pushUndoStop()
          editor.executeEdits('personal-snippet', [{ range, text: code, forceMoveMarkers: true }])
          editor.pushUndoStop()
          editor.focus()
        }
      },
      find() {
        void editor.getAction('actions.find')?.run()
      },
      selected() {
        const sel = editor.getSelection()
        return sel ? editor.getModel()?.getValueInRange(sel) || '' : ''
      },
    }
    return () => {
      mute.current = true
      current.current = ''
      for (const sub of listeners) sub.dispose()
      editor.setModel(null)
      editor.dispose()
      instance.current = null
      for (const model of store.current.values()) model.dispose()
      store.current.clear()
      ref.current = null
    }
  }, [props.workspace])
  useLayoutEffect(() => {
    const editor = instance.current
    if (!editor) return
    mute.current = true
    try {
      const path = props.path,
        value = props.files[path] ?? ''
      let model = store.current.get(path)
      if (!model) {
        const uri = monaco.Uri.from({
          scheme: 'inmemory',
          path: '/account-' + user.id + '/draft-' + props.workspace + '/' + path,
        })
        model = monaco.editor.createModel(value, grammar(path), uri)
        // Empty files on Windows otherwise inherit CRLF while the bundled
        // teaching sources and Linux toolchains use LF. Retain explicit EOLs.
        if (!/[\r\n]/.test(value)) model.setEOL(monaco.editor.EndOfLineSequence.LF)
        model.updateOptions({ tabSize: user.prefs.indent || 4, insertSpaces: true })
        store.current.set(path, model)
      } else if (model.getValue() !== value) {
        model.pushEditOperations([], [{ range: model.getFullModelRange(), text: value }], () => null)
      }
      if (current.current !== path) {
        current.current = path
        editor.setModel(model)
        const pos = props.view.current.positions?.[path]
        if (pos) {
          editor.setPosition({ lineNumber: pos.line, column: pos.column })
          editor.setScrollTop(pos.scroll)
          editor.setScrollLeft(pos.left)
        }
      }
      for (const [name, m] of store.current)
        if (!(name in props.files)) {
          m.dispose()
          store.current.delete(name)
        }
    } finally {
      mute.current = false
    }
    updatePosition()
  }, [props.path, props.workspace, props.files])
  useEffect(() => {
    monaco.editor.setTheme(dark ? 'vs-dark' : 'vs')
    instance.current?.updateOptions({
      fontSize: props.font,
      lineHeight: Math.round(props.font * 1.6),
      lineNumbers: user.prefs.lineNumbers === false ? 'off' : 'on',
      wordWrap: user.prefs.wrap ? 'on' : 'off',
    })
  }, [props.font, dark, user.prefs.wrap, user.prefs.lineNumbers])
  return <div className="monaco-mount" ref={el} />
}
