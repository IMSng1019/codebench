import type { ProblemMeta } from './types'

// The server still identifies the problem. Discard URL extras before even
// sending the user's input to CodeBench, including from the preview dialog.
export function problemInput(raw: string) {
  const value = raw.trim().split(/[?#]/, 1)[0]
  if (value.includes('@')) throw new Error('请使用不含账号信息的原题链接。')
  return value
}

// Only canonical paths emitted by core.problems.identify are navigation
// targets. Match the literal string before any browser URL normalization.
export function problemIdentity(url: string) {
  const luogu = /^https:\/\/www\.luogu\.com\.cn\/problem\/(P[1-9]\d{0,8})$/.exec(url)
  if (luogu) return { platform: 'luogu', id: luogu[1] }
  const cf = /^https:\/\/codeforces\.com\/problemset\/problem\/([1-9]\d{0,8}\/[A-Z][A-Z0-9]{0,7})$/.exec(
    url,
  )
  if (cf) return { platform: 'cf', id: cf[1] }
  const school = /^https:\/\/www\.oj7\.cn\/(?:d\/([^/]+)\/)?p\/([^/]+)$/.exec(url)
  if (!school) return
  try {
    const domain = decodeURIComponent(school[1] ?? '')
    const pid = decodeURIComponent(school[2])
    const part = /^[\p{L}\p{N}_-][\p{L}\p{N}_.-]{0,63}$/u
    if (!part.test(pid) || encodeURIComponent(pid) !== school[2]) return
    if (domain && (!part.test(domain) || encodeURIComponent(domain) !== school[1])) return
    return { platform: 'oj7', id: 'oj7:' + domain + ':' + pid }
  } catch {
    return
  }
}

export function problemUrl(problem: Pick<ProblemMeta, 'url' | 'id' | 'platform'>) {
  const match = problem.url && problemIdentity(problem.url)
  if (match && match.id === problem.id && match.platform === problem.platform) return problem.url
}
