import { consume } from '../api/sse'
import type { Sample } from './samples'

/** 模拟逐段传输，复用正式解析器与取消路径。 */
export function replay(item: Sample, signal: AbortSignal, append: (text: string) => void) {
  const parts = ['2024 年，', '澄川银行', '实现', item.note, ' ' + item.value, ' 亿元，',
    '同比增长 ', item.growth + '%。']
  let seq = 0
  let timer: number
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      function emit(event: string, data: object) {
        const payload = { trace_id: 'demo', turn_id: 'demo', seq: ++seq, event, data }
        controller.enqueue(new TextEncoder().encode('event: ' + event + '\ndata: ' + JSON.stringify(payload) + '\n\n'))
      }
      emit('status', { stage: 'answer', message: '模拟回答' })
      timer = window.setInterval(() => {
        if (parts.length) return emit('content', { delta: parts.shift() })
        clearInterval(timer)
        emit('done', { status: 'COMPLETED' })
        controller.close()
      }, 360)
    },
    cancel() { clearInterval(timer) },
  })
  const response = new Response(stream, { headers: { 'Content-Type': 'text/event-stream' } })
  return consume(response, signal, event => {
    if (event.event === 'content') append(event.data.delta)
  })
}
