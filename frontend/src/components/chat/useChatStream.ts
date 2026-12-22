import { onBeforeUnmount, shallowRef } from 'vue'
import { listTurns, type Citation, type Terminal, type Turn } from '../../api/conversations'
import { ask } from '../../api/http'
import { ApiError } from '../../api/transport'
import type { Ask, StreamEvent } from '../../types/api'
import { failure } from '../../views/accountText'

type Data<K> = Extract<StreamEvent, { event: K }>['data']

export interface LiveTurn {
  id: string
  question: string
  answer: string
  citations: Citation[]
  stages: Data<'status'>[]
  usage?: Data<'usage'>
  status: Terminal | 'STREAMING' | 'CONFIRMING' | 'UNKNOWN'
  trace: string
  error: string
}

/** 断开 SSE 后只用历史确认终态，短暂等待后允许手工刷新。 */
export async function confirmTurn(id: string, turnId: string, signal: AbortSignal) {
  for (const delay of [0, 200, 500, 900, 1600]) {
    if (delay) await new Promise(resolve => setTimeout(resolve, delay))
    signal.throwIfAborted()
    const page = await listTurns(id, 0, signal)
    const turn = page.items.find(item => item.id === turnId)
    if (turn && turn.status !== 'STREAMING') return turn
  }
}

function applyEvent(turn: LiveTurn, event: StreamEvent): LiveTurn {
  const next = { ...turn, id: event.turn_id, trace: event.trace_id }
  switch (event.event) {
    case 'status':
      if (next.stages.at(-1)?.message !== event.data.message) next.stages = [...next.stages, event.data]
      break
    case 'content': next.answer += event.data.delta; break
    case 'citation': next.citations = [...next.citations, event.data]; break
    case 'usage': next.usage = event.data; break
    case 'error': next.error = event.data.message; break
    case 'done': next.status = event.data.status; break
  }
  return next
}

/** 只保留当前会话的临时正文，退出、切库和访问中止时释放。 */
export function useChatStream() {
  const live = shallowRef<LiveTurn>()
  let lifetime = new AbortController()
  let reader: AbortController | undefined

  function clear() {
    lifetime.abort()
    lifetime = new AbortController()
    live.value = undefined
  }

  function stop() {
    reader?.abort()
  }

  function reconcile(turn: Turn, temporary: LiveTurn) {
    live.value = { ...temporary, status: turn.status }
  }

  async function readTerminal(id: string, turn: LiveTurn, signal: AbortSignal) {
    live.value = { ...turn, status: 'CONFIRMING' }
    try {
      const saved = turn.id && await confirmTurn(id, turn.id, signal)
      if (signal.aborted) return
      if (saved) reconcile(saved, turn)
      else live.value = { ...turn, status: 'UNKNOWN' }
    } catch (error) {
      if (!signal.aborted) live.value = { ...turn, status: 'UNKNOWN', error: failure(error) }
    }
  }

  async function start(id: string, body: Ask, revoked: (message: string) => void) {
    const { signal } = lifetime
    const stream = new AbortController()
    reader = stream
    live.value = { id: '', question: body.question, answer: '', citations: [], stages: [],
      status: 'STREAMING', trace: '', error: '' }
    try {
      await ask(id, body, AbortSignal.any([signal, stream.signal]), event => {
        if (event.event === 'error' && ['ACCESS_REVOKED', 'UNAUTHENTICATED'].includes(event.data.code)) {
          revoked(event.data.message)
        }
        if (!signal.aborted && live.value) live.value = applyEvent(live.value, event)
      })
    } catch (error) {
      const turn = live.value
      if (signal.aborted || !turn) return
      if (!turn.id && error instanceof ApiError) {
        live.value = { ...turn, status: 'FAILED', error: error.message, trace: error.traceId }
      } else {
        await readTerminal(id, { ...turn, error: stream.signal.aborted ? '' : failure(error) }, signal)
      }
    } finally {
      if (reader === stream) reader = undefined
    }
  }

  onBeforeUnmount(clear)
  return { live, clear, stop, start }
}
