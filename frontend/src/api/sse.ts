import type { StreamEvent } from '../types/api'

/** 按空行分帧，分隔符和多字节字符都可能跨包。 */
async function* frames(body: ReadableStream<Uint8Array>, signal: AbortSignal) {
  const reader = body.getReader()
  const decoder = new TextDecoder('utf-8', { fatal: true })
  let buffer = ''
  const stop = () => { void reader.cancel().catch(() => {}) }
  signal.addEventListener('abort', stop, { once: true })
  try {
    while (true) {
      signal.throwIfAborted()
      const { done, value } = await reader.read()
      signal.throwIfAborted()
      buffer += decoder.decode(value, { stream: !done })
      // 暂留包尾 CR，等下一包判断是否为 CRLF。
      buffer = buffer.replace(/\r\n|\r(?=.)/gs, '\n')
      if (done) buffer = buffer.replace(/\r$/, '\n')
      let end
      while ((end = buffer.indexOf('\n\n')) >= 0) {
        signal.throwIfAborted()
        yield buffer.slice(0, end)
        buffer = buffer.slice(end + 2)
      }
      if (done) return
    }
  } finally {
    signal.removeEventListener('abort', stop)
    stop()
    reader.releaseLock()
  }
}

function parse(frame: string): StreamEvent | undefined {
  const lines = frame.split('\n')
  const fields = (key: string) => lines.filter(line => line.startsWith(key + ':'))
    .map(line => line.slice(key.length + 1).replace(/^ /, ''))
  const data = fields('data')
  if (!data.length) return
  let event: StreamEvent
  try { event = JSON.parse(data.join('\n')) }
  catch { throw new Error('事件数据无法解析') }
  if (typeof event?.trace_id !== 'string' || !event.trace_id ||
    typeof event.turn_id !== 'string' || !event.turn_id || !event.data ||
    event.event !== fields('event').at(-1) || !validPayload(event)) {
    throw new Error('事件格式异常')
  }
  return event
}

function validPayload(e: StreamEvent) {
  switch (e.event) {
    case 'status': return typeof e.data.stage === 'string' && typeof e.data.message === 'string'
    case 'content': return typeof e.data.delta === 'string'
    case 'citation': return Number.isInteger(e.data.n) && e.data.n > 0 && typeof e.data.title === 'string'
    case 'usage': return Number.isFinite(e.data.elapsed_ms) &&
      [e.data.input_tokens, e.data.output_tokens, e.data.ttft_ms].every(n => n === null || Number.isFinite(n))
    case 'done': return ['COMPLETED', 'FAILED', 'STOPPED'].includes(e.data.status)
    case 'error': return typeof e.data.code === 'string' && !!e.data.code && typeof e.data.message === 'string'
    default: return false
  }
}

/** 按 SP-09 验证同轮递增序号。断流不推断服务端终态。 */
export async function consume(response: Response, signal: AbortSignal, receive: (e: StreamEvent) => void) {
  if (!response.body || !response.headers.get('Content-Type')?.startsWith('text/event-stream')) {
    throw new Error('未收到事件流')
  }
  const start = performance.now()
  let turn: string | undefined
  let traceId = response.headers.get('X-Trace-ID')
  let seq = 0
  let stage = 'stream'
  let code = ''
  let ttftMs: number | undefined
  let usage: Extract<StreamEvent, { event: 'usage' }>['data'] | undefined
  try {
    for await (const frame of frames(response.body, signal)) {
      signal.throwIfAborted()
      const e = parse(frame)
      if (!e) continue
      traceId ??= e.trace_id
      turn ??= e.turn_id
      if (e.seq !== ++seq || e.trace_id !== traceId || e.turn_id !== turn ||
        (seq === 1 && e.event !== 'status') || (usage && e.event === 'usage') ||
        (code && (e.event !== 'done' || e.data.status !== 'FAILED'))) throw new Error('事件顺序异常')
      if (e.event === 'content' && e.data.delta) ttftMs ??= performance.now() - start
      if (e.event === 'usage') usage = e.data
      if (e.event === 'error') code = e.data.code
      if (e.event === 'done') stage = e.data.status
      receive(e)
      if (e.event === 'done') return e.data.status
    }
    throw new Error('连接中断，请查看历史确认状态')
  } finally {
    if (stage === 'stream') stage = signal.aborted ? 'ABORTED' : 'INTERRUPTED'
    console.debug({ traceId, stage, code, ttftMs, inputTokens: usage?.input_tokens,
      outputTokens: usage?.output_tokens, elapsedMs: performance.now() - start })
  }
}
