import { read, type Page } from './admin'
import { blob, json } from './http'
import { documentPath, libraryPath, type Library, type LibraryDocument } from './libraryAccess'

export interface LibraryInput { name: string; description: string; graph_enabled: boolean }
export interface UploadOptions {
  parser: 'auto' | 'pymupdf' | 'mineru' | 'mineru_api'
  company: string
  year: number | ''
  document_type: string
  graph_scope: 'off' | 'document' | 'sections' | 'pages'
  graph_sections: string
  graph_pages: string
}
export interface UploadResult { duplicate: boolean; document_id: string; task_id: string }
export interface IngestTask {
  task_id: string
  status: 'PENDING' | 'PROCESSING' | 'COMPLETED' | 'FAILED' | 'CANCELLED'
  stage: string
  error_code: string | null
  warnings: string[]
  created_at: string
  elapsed_ms: number | null
}
export interface Chunk {
  chunk_id: string
  source_path?: string
  chunk_type?: string
  row_index?: number
  row_count?: number
  quality?: string
  ordinal: number
  paragraph: number
  start_line: number
  end_line: number
  text: string
  page?: number | null
  section?: string | null
  asset_id?: string | null
  search_text?: string | null
  figure_kind?: string | null
  figure_title?: string | null
}

export const isPdf = (name: string) => /\.pdf$/i.test(name)

export function saveLibrary(body: LibraryInput, signal: AbortSignal, kbId?: string) {
  return json<Library>(kbId ? libraryPath(kbId) : '/knowledge-bases', {
    method: kbId ? 'PUT' : 'POST', body, signal,
  })
}

export function deleteLibrary(kbId: string, signal: AbortSignal) {
  return json(libraryPath(kbId), { method: 'DELETE', signal })
}

export function uploadDocument(kbId: string, file: File, options: UploadOptions, signal: AbortSignal) {
  const body = new FormData()
  body.set('file', file)
  body.set('parser', isPdf(file.name) ? options.parser : 'auto')
  for (const field of ['company', 'year', 'document_type'] as const) {
    const value = String(options[field]).trim()
    if (value) body.set(field, value)
  }
  body.set('graph_scope', options.graph_scope)
  if (options.graph_scope === 'sections') body.set('graph_sections', options.graph_sections.trim())
  if (options.graph_scope === 'pages') body.set('graph_pages', options.graph_pages.trim())
  return json<UploadResult>(libraryPath(kbId) + '/documents', { method: 'POST', body, signal })
}

export function reindex(doc: LibraryDocument, body: {
  company: string; ticker: string; year: number | null; document_type: string; aliases: string[]
}, signal: AbortSignal) {
  return json<IngestTask>(documentPath(doc.document_id, doc.knowledge_base_id, '/reindex'), {
    method: 'POST', body, signal,
  })
}

export function readDocument(kbId: string, id: string, signal: AbortSignal) {
  return read<LibraryDocument>(documentPath(id, kbId), signal)
}

export function deleteDocument(kbId: string, id: string, signal: AbortSignal) {
  return json(documentPath(id, kbId), { method: 'DELETE', signal })
}

export function listChunks(kbId: string, id: string, offset: number, signal: AbortSignal) {
  return read<Page<Chunk>>(documentPath(id, kbId, '/chunks', offset), signal)
}

export async function readChunk(kbId: string, id: string, chunkId: string, signal: AbortSignal) {
  const path = documentPath(id, kbId, '/chunks')
  const result = await read<Page<Chunk>>(`${path}&chunk_id=${encodeURIComponent(chunkId)}&limit=1`, signal)
  return result.items[0]
}

export function readOriginal(kbId: string, id: string, pdf: boolean, signal: AbortSignal) {
  return blob(documentPath(id, kbId, '/file'), signal, pdf ? 'application/pdf' : 'text/plain').then(result => result.data)
}

export async function readPdfPage(kbId: string, id: string, page: number, signal: AbortSignal) {
  const result = await blob(documentPath(id, kbId, `/file/pages/${page}`), signal, 'image/png')
  const pages = Number(result.headers.get('X-PDF-Pages'))
  if (!Number.isInteger(pages) || pages < page) throw new Error('PDF 总页数无效。')
  return { data: result.data, pages }
}

export function readFigure(kbId: string, id: string, assetId: string, signal: AbortSignal) {
  return blob(documentPath(id, kbId, '/assets/' + encodeURIComponent(assetId)), signal, 'image/png').then(result => result.data)
}

const taskPath = (id: string) => '/tasks/' + encodeURIComponent(id)

export function readTask(id: string, signal: AbortSignal) {
  return read<IngestTask>(taskPath(id), signal)
}

export function cancelTask(id: string, signal: AbortSignal) {
  return json<IngestTask>(taskPath(id) + '/cancel', { method: 'POST', signal })
}
