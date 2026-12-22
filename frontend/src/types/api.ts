/** SP-09、SP-12 的传输字段沿用后端命名。 */
export interface User {
  id: string
  username: string
  enabled: boolean
  role: 'user' | 'knowledge_admin' | 'system_admin'
  group_ids: string[]
}
export interface Session { access_token: string; token_type: 'bearer'; user: User }
export interface Ask { question: string; kb_ids: string[]; mode?: 'fast' | 'smart'; web?: boolean }
interface Locator {
  knowledge_base_id?: string
  document_id: string
  chunk_id: string
  filename: string
  page: number | null
  section: string | null
  paragraph: number
  start_line?: number
  end_line?: number
  asset_id: string | null
}
interface Payload {
  status: { stage: string; message: string }
  citation: {
    n: number
    kind: 'text' | 'table' | 'figure' | 'web'
    title: string
    locator: Locator | null
    url: string | null
    published_at: string | null
    available: boolean
  }
  content: { delta: string }
  usage: {
    input_tokens: number | null
    output_tokens: number | null
    elapsed_ms: number
    ttft_ms: number | null
  }
  error: { code: string; message: string }
  done: { status: 'COMPLETED' | 'STOPPED' | 'FAILED' }
}
export type StreamEvent = {
  [K in keyof Payload]: {
    trace_id: string
    turn_id: string
    seq: number
    event: K
    data: Payload[K]
  }
}[keyof Payload]
