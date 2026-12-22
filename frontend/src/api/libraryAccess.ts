import { json } from './http'
import { PAGE_SIZE, read, withQuery, type Page } from './admin'

export interface Library { id: string; name?: string; description?: string }
export interface LibraryDocument { document_id: string; filename: string; status: string }
export interface Subject { subject_type: 'user' | 'group'; subject_id: string }
export interface Grant extends Subject { level: 'read' | 'manage' }
export interface DocumentRule { mode: 'inherit' | 'restricted'; subjects: Subject[] }

const libraryPath = (id: string) => '/knowledge-bases/' + encodeURIComponent(id)
const documentPath = (id: string, kbId: string) => withQuery(
  '/documents/' + encodeURIComponent(id) + '/permissions', { kb_id: kbId },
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
  return read<DocumentRule>(documentPath(documentId, kbId), signal)
}

export function saveRule(kbId: string, documentId: string, body: DocumentRule, signal: AbortSignal) {
  return json<DocumentRule>(documentPath(documentId, kbId), { method: 'PUT', body, signal })
}
