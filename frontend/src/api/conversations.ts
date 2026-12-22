import { PAGE_SIZE, read, withQuery, type Page } from './admin'
import { json } from './http'
import type { StreamEvent } from '../types/api'

export type Citation = Extract<StreamEvent, { event: 'citation' }>['data']
export type Terminal = Extract<StreamEvent, { event: 'done' }>['data']['status']

export interface Conversation {
  id: string
  title: string
  kb_ids: string[]
  updated_at: string
}

interface LocalHistoryCitation extends NonNullable<Citation['locator']> {
  n: number
  knowledge_base_id: string
  available: boolean
}

type HistoryCitation = LocalHistoryCitation | (Citation & { kind: 'web'; locator: null; url: string })

export interface Turn {
  id: string
  question: string
  answer: string
  status: Terminal | 'STREAMING'
  kind: string | null
  kb_ids: string[]
  citations: HistoryCitation[]
  trace_id: string
}

const path = (id: string) => '/conversations/' + encodeURIComponent(id)

export const listConversations = (offset: number, signal: AbortSignal) =>
  read<Page<Conversation>>(withQuery('/conversations', { offset, limit: PAGE_SIZE }), signal)

export const listTurns = (id: string, offset: number, signal: AbortSignal) =>
  read<Page<Turn>>(withQuery(path(id) + '/turns', { offset, limit: PAGE_SIZE }), signal)

export const createConversation = (kb_ids: string[], signal: AbortSignal) =>
  json<Conversation>('/conversations', { method: 'POST', body: { kb_ids }, signal })

export const deleteConversation = (id: string, signal: AbortSignal) =>
  json(path(id), { method: 'DELETE', signal })

/** 历史引用为平铺结构，和流内来源统一后交给同一预览组件。 */
export function historyCitation(item: HistoryCitation): Citation {
  if ('kind' in item) return item
  return {
    n: item.n, kind: item.asset_id ? 'figure' : 'text', title: item.filename,
    locator: item, url: null, published_at: null, available: item.available,
  }
}
