import { json } from './http'
import { PAGE_SIZE, read, withQuery, type Page } from './admin'

export interface Library {
  id: string
  name?: string
  description?: string
  graph_enabled?: boolean
  can_manage: boolean
  status?: string
}
export interface LibraryDocument {
  knowledge_base_id: string
  document_id: string
  filename: string
  status: string
  task_id: string | null
  chunk_count: number
  parser: string
  error_code: string | null
  warnings: string[]
  graph_ready: boolean
  index_kind?: string
  metadata_sources?: string[]
  ticker?: string
  aliases?: string[]
  rebuild_task_id?: string
  company: string
  year: number | null
  document_type: string
}
export interface Subject { subject_type: 'user' | 'group'; subject_id: string }
export interface Grant extends Subject { level: 'read' | 'manage' }
export interface DocumentRule { mode: 'inherit' | 'restricted'; subjects: Subject[] }

export const libraryPath = (id: string) => '/knowledge-bases/' + encodeURIComponent(id)
export const documentPath = (id: string, kbId: string, suffix = '', offset?: number) => withQuery(
  '/documents/' + encodeURIComponent(id) + suffix, { kb_id: kbId, offset, limit: offset === undefined ? undefined : PAGE_SIZE },
)

export function listLibraries(signal: AbortSignal) {
  return read<Library[]>('/knowledge-bases', signal)
}

export function listDocuments(kbId: string, offset: number, signal: AbortSignal) {
  return read<Page<LibraryDocument>>(withQuery(libraryPath(kbId) + '/documents', { offset, limit: PAGE_SIZE }), signal)
}

export function readGrants(kbId: string, signal: AbortSignal) {
  return read<Grant[]>(libraryPath(kbId) + '/grants', signal)
}

export function saveGrants(kbId: string, body: Grant[], signal: AbortSignal) {
  return json<Grant[]>(libraryPath(kbId) + '/grants', { method: 'PUT', body, signal })
}

export function readRule(kbId: string, documentId: string, signal: AbortSignal) {
  return read<DocumentRule>(documentPath(documentId, kbId, '/permissions'), signal)
}

export function saveRule(kbId: string, documentId: string, body: DocumentRule, signal: AbortSignal) {
  return json<DocumentRule>(documentPath(documentId, kbId, '/permissions'), { method: 'PUT', body, signal })
}
