import type { Citation } from './conversations'
import { json } from './http'

export const localChannels = ['dense', 'sparse', 'bm25', 'graph'] as const
export const topKChannels = [...localChannels, 'hyde'] as const
export type LocalChannel = typeof localChannels[number]
export type TopKChannel = typeof topKChannels[number]

export interface ExperimentInput {
  question: string
  kb_ids: string[]
  mode: 'fast' | 'smart'
  channels: Array<LocalChannel | 'web'>
  web: boolean
  hyde: 'auto' | 'on' | 'off'
  rerank: boolean
  graph_hops: 1 | 2 | null
  top_k: Record<TopKChannel, number>
  rrf_k: number
}

export interface GraphEdge {
  subject: string
  predicate: string
  object_name: string
  key: string
  quote: string
}

export interface ExperimentHit {
  key: string
  text: string
  score: number
  rank: number
  locator: (NonNullable<Citation['locator']> & { knowledge_base_id: string; chunk_type?: string; source_path?: string; quality?: string; row_count?: number }) | null
  path: GraphEdge[]
  url: string | null
  title: string
  published_at: string | null
}

export interface RecallList {
  status: 'ok' | 'empty' | 'skipped' | 'failed'
  reason: string | null
  hits: ExperimentHit[]
  elapsed_ms: number
}

export interface RankedHit {
  key: string
  fused_rank: number
  fused_score: number
  contributions: Record<string, number>
  rerank_rank: number | null
  rerank_score: number | null
}

export interface ExperimentResult {
  trace_id: string
  coverage?: Array<{ question: string; candidates: number; selected: number; tables: number }>
  understanding: {
    intent: 'CHAT' | 'KNOWLEDGE' | 'ANALYSIS'
    resolved: string
    rewrite: string
    entities: string[]
    years: number[]
    subquestions?: string[]
    expansions: string[]
    clarify: boolean
    conceptual: boolean
    hyde: string
    hyde_status: RecallList['status']
    degraded: boolean
  }
  lists: Record<string, RecallList>
  ranking: RankedHit[]
  context: { text: string; keys: string[] }[]
  node_ms: Record<string, number>
  rerank_status: RecallList['status']
}

export async function runExperiment(body: ExperimentInput, signal: AbortSignal) {
  const result = await json<ExperimentResult>('/retrieval/experiments', { method: 'POST', body, signal })
  if (!result) throw new Error('实验接口响应为空。')
  return result
}
