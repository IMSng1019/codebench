export class ApiError extends Error {
  constructor(message: string, readonly status: number, readonly code: string) {
    super(message)
  }
}

export function csrf(): string {
  return document.cookie.match(/(?:^|;\s*)(?:__Host-)?cbcsrf=([^;]+)/)?.[1] ?? ''
}

export async function api<T = any>(path: string, options: RequestInit = {}): Promise<T> {
  if (!path.startsWith('/') || path.includes('\\') || path.startsWith('//')) throw new Error('无效请求路径')
  const headers = new Headers(options.headers)
  if (options.method && options.method !== 'GET') {
    headers.set('X-CSRFToken', csrf())
    if (!headers.has('Content-Type')) headers.set('Content-Type', 'application/json')
  }
  const response = await fetch('/api' + path, {
    ...options, credentials: 'same-origin', cache: 'no-store', redirect: 'error', headers,
  })
  if (response.status === 204) return undefined as T
  const result = await response.json().catch(() => null)
  if (!response.ok || result == null) {
    if (response.status === 401 && path !== '/auth/login') window.dispatchEvent(new Event('cb:expired'))
    throw new ApiError(result?.error || '服务暂不可用，请稍后重试。', response.status, result?.code || 'server')
  }
  return result
}

export function post<T = any>(path: string, data: unknown = {}) {
  return api<T>(path, {method: 'POST', body: JSON.stringify(data)})
}
