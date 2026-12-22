import { useSession } from '../stores/session'
import { ApiError, readJson, send } from './transport'
import { consume } from './sse'
import type { Ask, StreamEvent } from '../types/api'

interface Options {
  method?: 'GET' | 'POST' | 'PATCH' | 'DELETE' | 'PUT'
  body?: unknown
  signal?: AbortSignal
}

/** 调用方停止等待时，不取消其他请求共用的刷新。 */
function waitForRefresh(refresh: Promise<void>, signal?: AbortSignal) {
  if (!signal) return refresh
  signal.throwIfAborted()
  return new Promise<void>((resolve, reject) => {
    const cancel = () => reject(signal.reason)
    signal.addEventListener('abort', cancel, { once: true })
    refresh.then(resolve, reject).finally(() => signal.removeEventListener('abort', cancel))
  })
}

/** 只在响应头阶段处理 401。流已建立后绝不重放。 */
async function request<T>(path: string, options: Options,
  parse: (response: Response, signal: AbortSignal) => Promise<T>, accept = 'application/json') {
  const session = useSession()
  const signals = [session.requestSignal()]
  if (options.signal) signals.push(options.signal)
  const signal = AbortSignal.any(signals)
  const body = options.body instanceof FormData ? options.body : JSON.stringify(options.body)
  const protectedPath = !['/auth/login', '/auth/refresh', '/health'].includes(path)
  for (let attempt = 0; ; attempt++) {
    signal.throwIfAborted()
    const auth = session.current
    const headers = new Headers({ Accept: accept })
    if (typeof body === 'string') headers.set('Content-Type', 'application/json')
    if (protectedPath && auth) headers.set('Authorization', 'Bearer ' + auth.access_token)
    let response
    try {
      response = await send(path, { method: options.method, body, headers, signal, cache: 'no-store' })
    } catch (error) {
      signal.throwIfAborted()
      if (!(error instanceof ApiError && error.status === 401 && protectedPath)) throw error
      // 改密也用 401 表示旧密码错误。轮换成功后仍失败时保留登录态。
      if (attempt) {
        if (path !== '/auth/password' && auth === session.current) session.reset()
        throw error
      }
      if (auth === session.current) await waitForRefresh(session.renew(), options.signal)
      continue
    }
    signal.throwIfAborted()
    const result = await parse(response, signal)
    if (accept !== 'text/event-stream') signal.throwIfAborted()
    return result
  }
}

export function json<T>(path: string, options: Options = {}) {
  return request(path, options, readJson<T>)
}

export function blob(path: string, signal: AbortSignal, mime: string) {
  return request(path, { signal }, async response => {
    if (response.headers.get('Content-Type')?.split(';')[0] !== mime) {
      throw new ApiError(response.status, 'INVALID_CONTENT_TYPE', response.headers.get('X-Trace-ID') ?? '',
        '文件类型与预览不匹配。')
    }
    return { data: await response.blob(), headers: response.headers }
  }, mime)
}

export function ask(id: string, body: Ask, signal: AbortSignal, receive: (event: StreamEvent) => void) {
  const session = useSession()
  return request('/conversations/' + encodeURIComponent(id) + '/stream',
    { method: 'POST', body, signal }, (response, active) => consume(response, active, event => {
      if (event.event === 'error') {
        if (event.data.code === 'UNAUTHENTICATED') session.reset()
        if (event.data.code === 'ACCESS_REVOKED') session.select([])
      }
      receive(event)
    }), 'text/event-stream')
}
