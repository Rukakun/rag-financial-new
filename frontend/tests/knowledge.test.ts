import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { readFigure, readOriginal, readPdfPage, uploadDocument } from '../src/api/knowledge'
import { useSession } from '../src/stores/session'
import type { Session } from '../src/types/api'

const session: Session = {
  access_token: 'test-access', token_type: 'bearer',
  user: { id: 'owner', username: 'owner', enabled: true, role: 'knowledge_admin', group_ids: [] },
}
const fetcher = vi.fn<typeof fetch>()
const signal = new AbortController().signal

beforeEach(() => {
  setActivePinia(createPinia())
  useSession().reset(session)
  vi.stubGlobal('fetch', fetcher.mockReset())
})
afterEach(() => vi.unstubAllGlobals())

test('单文件用浏览器生成 multipart 边界，轮换令牌时保留文件与加工参数', async () => {
  fetcher.mockResolvedValueOnce(new Response(null, { status: 401 }))
    .mockResolvedValueOnce(Response.json({ ...session, access_token: 'renewed' }))
    .mockResolvedValueOnce(Response.json({ duplicate: true, document_id: 'doc', task_id: 'original' }))
  const file = new File(['synthetic'], 'annual.PDF')
  const result = await uploadDocument('reports', file, {
    parser: 'mineru', company: '示例银行', year: 2024, document_type: '',
    graph_scope: 'pages', graph_sections: '不适用', graph_pages: '2-4',
  }, signal)
  expect(result).toMatchObject({ duplicate: true, task_id: 'original' })
  for (const [path, request] of [fetcher.mock.calls[0]!, fetcher.mock.calls[2]!]) {
    expect(path).toBe('/api/v1/knowledge-bases/reports/documents')
    expect(new Headers(request?.headers).has('Content-Type')).toBe(false)
    expect(Array.from((request?.body as FormData).entries())).toEqual([
      ['file', file], ['parser', 'mineru'], ['company', '示例银行'], ['year', '2024'],
      ['graph_scope', 'pages'], ['graph_pages', '2-4'],
    ])
  }
  expect(new Headers(fetcher.mock.calls[2]?.[1]?.headers).get('Authorization')).toBe('Bearer renewed')
})

test('文件请求按所属库鉴权，拒绝错误类型与未授权的图表', async () => {
  fetcher.mockResolvedValueOnce(new Response('%PDF', { headers: { 'Content-Type': 'application/pdf' } }))
    .mockResolvedValueOnce(new Response('<html/>', { headers: { 'Content-Type': 'text/html', 'X-Trace-ID': 'media-1' } }))
    .mockResolvedValueOnce(Response.json({ code: 'NOT_FOUND' }, { status: 404 }))
  expect(await (await readOriginal('kb', 'doc', true, signal)).text()).toBe('%PDF')
  await expect(readOriginal('kb', 'doc', false, signal)).rejects.toMatchObject({
    code: 'INVALID_CONTENT_TYPE', traceId: 'media-1',
  })
  await expect(readFigure('kb', 'doc', 'asset/1', signal)).rejects.toMatchObject({ status: 404 })
  expect(fetcher.mock.calls[2]?.[0]).toBe('/api/v1/documents/doc/assets/asset%2F1?kb_id=kb')
  expect(fetcher.mock.calls[0]?.[1]?.cache).toBe('no-store')
  expect(new Headers(fetcher.mock.calls[0]?.[1]?.headers).get('Authorization')).toBe('Bearer test-access')
})

test('PDF 页面返回 PNG 与物理总页数，缺少有效页数时不接受预览', async () => {
  fetcher.mockResolvedValueOnce(new Response('page', {
    headers: { 'Content-Type': 'image/png', 'X-PDF-Pages': '8' },
  })).mockResolvedValueOnce(new Response('page', { headers: { 'Content-Type': 'image/png' } }))
  const result = await readPdfPage('bank', 'report', 3, signal)
  expect(result.pages).toBe(8)
  expect(await result.data.text()).toBe('page')
  expect(fetcher.mock.calls[0]?.[0]).toBe('/api/v1/documents/report/file/pages/3?kb_id=bank')
  await expect(readPdfPage('bank', 'report', 3, signal)).rejects.toThrow('PDF 总页数无效')
})

test('JSONL 只提交文件，自动识别信息并默认关闭图谱', async () => {
  fetcher.mockResolvedValueOnce(Response.json({ duplicate: false, document_id: 'doc', task_id: 'new' }))
  const file = new File(['{"name":"demo"}'], 'data.jsonl')
  await uploadDocument('reports', file, {
    parser: 'mineru', company: '', year: '', document_type: '',
    graph_scope: 'off', graph_sections: '', graph_pages: '',
  }, signal)
  expect(Array.from((fetcher.mock.calls[0]?.[1]?.body as FormData).entries())).toEqual([
    ['file', file], ['parser', 'auto'], ['graph_scope', 'off'],
  ])
})
