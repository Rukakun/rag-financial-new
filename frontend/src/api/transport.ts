/** 统一传输、追踪和公共错误。日志排除路径、请求正文和凭据。 */
export class ApiError extends Error {
  constructor(readonly status: number, readonly code: string, readonly traceId: string, message: string) {
    super(message)
  }
}

export async function send(path: string, options: RequestInit) {
  const start = performance.now()
  let traceId = ''
  let code = ''
  try {
    const response = await fetch('/api/v1' + path, {
      ...options, credentials: 'same-origin', redirect: 'error',
    })
    traceId = response.headers.get('X-Trace-ID') ?? ''
    if (!response.ok && !(path === '/health' && response.status === 503)) {
      const error = await response.json().catch(() => null)
      throw new ApiError(response.status, error?.code ?? 'HTTP_ERROR',
        traceId || error?.trace_id, error?.message ?? '请求失败，请稍后重试')
    }
    return response
  } catch (error) {
    code = error instanceof ApiError ? error.code : options.signal?.aborted ? 'ABORTED' : 'NETWORK'
    throw error
  } finally {
    console.debug({ traceId, stage: 'http', elapsedMs: performance.now() - start, code })
  }
}

export async function readJson<T>(response: Response): Promise<T | undefined> {
  return response.status === 204 ? undefined : response.json()
}
