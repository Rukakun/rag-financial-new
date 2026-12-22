/** 固定模拟流，故意拆开中文、换行和事件边界。 */
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { ask } from '../src/api/http'
import { consume } from '../src/api/sse'
import { useSession } from '../src/stores/session'

function frame(seq: number, event: string, data: object) {
  const payload = { trace_id: 't', turn_id: 'r', seq, event, data }
  return 'event: ' + event + '\r\ndata: ' + JSON.stringify(payload) + '\r\n\r\n'
}
const start = frame(1, 'status', { stage: 'answer', message: '生成中' })
const first = frame(2, 'content', { delta: '净利润' })
const second = frame(3, 'content', { delta: '增长' })
const done = frame(4, 'done', { status: 'COMPLETED' })
const headers = { 'Content-Type': 'text/event-stream; charset=utf-8' }
const response = (text: string) => new Response(text, { headers })
const input = { question: '利润？', kb_ids: ['a'] }
let controller: AbortController
beforeEach(() => {
  controller = new AbortController()
  setActivePinia(createPinia())
})
afterEach(() => { vi.unstubAllGlobals() })

test('逐字节解码 UTF-8 与 CRLF，心跳不产生事件', async () => {
  const bytes = new TextEncoder().encode(': ping\r\n\r\n' + start + first + second + done)
  const body = new ReadableStream({
    start(stream) {
      for (const byte of bytes) stream.enqueue(Uint8Array.of(byte))
      stream.close()
    },
  })
  let result = ''
  const status = await consume(new Response(body, { headers }), controller.signal, e => {
    if (e.event === 'content') result += e.data.delta
  })
  expect(status).toBe('COMPLETED')
  expect(result).toBe('净利润增长')
})

test('同包第二段前停止，后续新会话不继承旧内容', async () => {
  const fetcher = vi.fn().mockResolvedValueOnce(response(start + first + second + done))
    .mockResolvedValueOnce(response(start + frame(2, 'done', { status: 'STOPPED' })))
  vi.stubGlobal('fetch', fetcher)
  const received: string[] = []
  await expect(ask('old', input, controller.signal, e => {
    received.push(e.event)
    if (e.event === 'content') controller.abort()
  })).rejects.toMatchObject({ name: 'AbortError' })
  expect(received).toEqual(['status', 'content'])
  const next: string[] = []
  expect(await ask('new', input, new AbortController().signal, e => next.push(e.event))).toBe('STOPPED')
  expect(next).toEqual(['status', 'done'])
  expect(fetcher).toHaveBeenLastCalledWith('/api/v1/conversations/new/stream',
    expect.objectContaining({ method: 'POST', body: JSON.stringify(input) }))
})

test('等待字节时中止，释放底层 reader', async () => {
  const cancel = vi.fn()
  const body = new ReadableStream({ cancel })
  const pending = consume(new Response(body, { headers }), controller.signal, vi.fn())
  controller.abort()
  await expect(pending).rejects.toMatchObject({ name: 'AbortError' })
  expect(cancel).toHaveBeenCalledOnce()
  expect(body.locked).toBe(false)
})

test('后端 LF 帧保留引用与未知用量，终态回调内停止不覆盖完成', async () => {
  const citation = frame(2, 'citation', { n: 1, title: '年报', kind: 'text', available: true,
    locator: { document_id: 'doc', chunk_id: 'c', filename: '年报.pdf', page: 8,
      section: null, paragraph: 1, asset_id: null }, url: null, published_at: null })
  const usage = frame(4, 'usage', { input_tokens: null, output_tokens: null, elapsed_ms: 9, ttft_ms: 5 })
  const text = start + citation + frame(3, 'content', { delta: '增长 [1]' }) + usage +
    frame(5, 'done', { status: 'COMPLETED' })
  const events: string[] = []
  const outcome = await consume(response(text.replaceAll('\r\n', '\n')), controller.signal, e => {
    events.push(e.event)
    if (e.event === 'usage') expect(e.data.input_tokens).toBeNull()
    if (e.event === 'done') controller.abort()
  })
  expect(outcome).toBe('COMPLETED')
  expect(events).toEqual(['status', 'citation', 'content', 'usage', 'done'])
})

test.each([start, start + second, start + first + first, start + first.replace('"r"', '"x"'),
  start + first.replace('event: content', 'event: error')])('拒绝断流或错序帧 %#', async text => {
  await expect(consume(response(text), controller.signal, vi.fn())).rejects.toThrow()
})

test('流内失败保留已输出内容，不重放', async () => {
  const failed = frame(3, 'error', { code: 'ALL_CHANNELS_FAILED', message: '不可用' })
  const fetcher = vi.fn().mockResolvedValue(response(start + first + failed + frame(4, 'done', { status: 'FAILED' })))
  vi.stubGlobal('fetch', fetcher)
  const receive = vi.fn()
  expect(await ask('a', input, controller.signal, receive)).toBe('FAILED')
  expect(receive.mock.calls.map(([e]) => e.event)).toEqual(['status', 'content', 'error', 'done'])
  expect(fetcher).toHaveBeenCalledOnce()
})

test('流内撤权清空范围并中止后续帧', async () => {
  useSession().select(['a'])
  const error = frame(2, 'error', { code: 'ACCESS_REVOKED', message: '权限已撤销' })
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response(start + error + second)))
  const receive = vi.fn()
  await expect(ask('a', input, controller.signal, receive)).rejects.toMatchObject({ name: 'AbortError' })
  expect(receive).toHaveBeenCalledTimes(2)
  expect(useSession().scope).toEqual([])
})
