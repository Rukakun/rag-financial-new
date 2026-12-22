/** 离线模拟接口，覆盖轮换、身份清理与请求隔离。 */
import { beforeEach, afterEach, expect, test, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { useSession } from '../src/stores/session'
import { json } from '../src/api/http'
import type { Session } from '../src/types/api'

const login = (token: string, id = 'a'): Session => ({
  access_token: token, token_type: 'bearer',
  user: { id, username: id, role: 'user', enabled: true, group_ids: [] },
})
const denied = () => Response.json({ code: 'UNAUTHENTICATED', message: '失效' }, { status: 401 })
const fetchMock = vi.fn<typeof fetch>()
beforeEach(() => {
  setActivePinia(createPinia())
  useSession().reset(login('old'))
  vi.stubGlobal('fetch', fetchMock.mockReset())
})
afterEach(() => { vi.unstubAllGlobals() })

test('并发请求只轮换一次，按新令牌重试并处理 204', async () => {
  fetchMock.mockImplementation(async (url, options) => {
    if (url === '/api/v1/auth/refresh') return Response.json(login('new'))
    const headers = new Headers(options?.headers)
    if (headers.get('Authorization') === 'Bearer old') return denied()
    expect(headers.get('Authorization')).toBe('Bearer new')
    return new Response(null, { status: 204 })
  })
  expect(await Promise.all([json('/a'), json('/b')])).toEqual([undefined, undefined])
  expect(fetchMock).toHaveBeenCalledTimes(5)
  expect(fetchMock.mock.calls.filter(([url]) => url === '/api/v1/auth/refresh')).toHaveLength(1)
})

test.each([401, 403, 503])('刷新失败 %s 清空身份与选库，取消旧请求', async status => {
  const store = useSession()
  store.select(['bank'])
  const old = store.requestSignal()
  fetchMock.mockResolvedValueOnce(denied()).mockResolvedValueOnce(new Response(null, { status }))
  await expect(json('/me')).rejects.toMatchObject({ status })
  expect(store.current).toBeUndefined()
  expect(store.scope).toEqual([])
  expect(old.aborted).toBe(true)
  expect(fetchMock).toHaveBeenCalledTimes(2)
})

test('刷新期间切换账号，迟到结果不覆盖新身份', async () => {
  const store = useSession()
  fetchMock.mockResolvedValueOnce(Response.json(login('late')))
  const pending = store.renew()
  store.reset(login('new', 'b'))
  await expect(pending).rejects.toMatchObject({ name: 'AbortError' })
  expect(store.current?.user.id).toBe('b')
})

test('切库后忽略不响应取消的旧请求', async () => {
  fetchMock.mockResolvedValueOnce(Response.json({ items: [1] }))
  const pending = json('/items')
  useSession().select(['other'])
  await expect(pending).rejects.toMatchObject({ name: 'AbortError' })
})

test('取消等待不打断其他请求共享的刷新', async () => {
  const controller = new AbortController()
  let complete!: (response: Response) => void
  fetchMock.mockResolvedValueOnce(denied()).mockResolvedValueOnce(denied())
    .mockImplementationOnce(() => new Promise(resolve => { complete = resolve }))
    .mockResolvedValueOnce(Response.json({ ok: true }))
  const first = json('/a', { signal: controller.signal })
  const second = json('/b')
  await vi.waitFor(() => expect(complete).toBeDefined())
  controller.abort()
  await expect(first).rejects.toMatchObject({ name: 'AbortError' })
  complete(Response.json(login('new')))
  expect(await second).toEqual({ ok: true })
  expect(fetchMock).toHaveBeenCalledTimes(4)
})

test('403 只返回权限错误和追踪标识，不刷新、不注销', async () => {
  fetchMock.mockResolvedValueOnce(Response.json({ code: 'FORBIDDEN' },
    { status: 403, headers: { 'X-Trace-ID': 't1' } }))
  await expect(json('/admin')).rejects.toMatchObject({ code: 'FORBIDDEN', traceId: 't1' })
  expect(useSession().current).toBeDefined()
  expect(fetchMock).toHaveBeenCalledTimes(1)
})
