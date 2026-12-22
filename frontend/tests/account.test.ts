import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { changePassword, signIn, signOut } from '../src/api/account'
import { resetPassword, updateUser } from '../src/api/admin'
import { useSession } from '../src/stores/session'
import type { Session } from '../src/types/api'

const auth: Session = { access_token: 'old', token_type: 'bearer', user: {
  id: 'operator', username: 'operator', role: 'system_admin', enabled: true, group_ids: [],
} }
const fetcher = vi.fn<typeof fetch>()
const denied = () => Response.json({ code: 'UNAUTHENTICATED', message: '失效' }, { status: 401 })
const empty = () => new Response(null, { status: 204 })

beforeEach(() => {
  setActivePinia(createPinia())
  vi.stubGlobal('fetch', fetcher.mockReset())
})
afterEach(() => vi.unstubAllGlobals())

test('登录请求独立发送，失败时不尝试凭据刷新', async () => {
  const signal = new AbortController().signal
  fetcher.mockResolvedValueOnce(denied()).mockResolvedValueOnce(Response.json(auth))
  await expect(signIn('operator', 'wrong', signal)).rejects.toMatchObject({ status: 401 })
  expect(useSession().current).toBeUndefined()
  await signIn('operator', 'demo-password', signal)
  expect(useSession().current).toEqual(auth)
  expect(fetcher.mock.calls.map(([url]) => url)).toEqual(['/api/v1/auth/login', '/api/v1/auth/login'])
  expect(fetcher.mock.calls[1]?.[1]).toMatchObject({ credentials: 'same-origin', method: 'POST' })
})

test('旧密码错误保留本人身份，修改成功后取消旧请求', async () => {
  const store = useSession()
  store.reset(auth)
  store.select(['library'])
  const old = store.requestSignal()
  fetcher.mockResolvedValueOnce(denied()).mockResolvedValueOnce(Response.json({ ...auth, access_token: 'fresh' }))
    .mockResolvedValueOnce(denied()).mockResolvedValueOnce(empty())
  await expect(changePassword('wrong', 'new-password-demo')).rejects.toMatchObject({ status: 401 })
  expect(store.current?.access_token).toBe('fresh')
  expect(store.scope).toEqual(['library'])
  await changePassword('old-password-demo', 'new-password-demo')
  expect(store.current).toBeUndefined()
  expect(store.scope).toEqual([])
  expect(old.aborted).toBe(true)
})

test('访问凭据过期后先轮换再退出，撤销服务端会话', async () => {
  useSession().reset(auth)
  fetcher.mockResolvedValueOnce(denied()).mockResolvedValueOnce(Response.json({ ...auth, access_token: 'fresh' }))
    .mockResolvedValueOnce(empty())
  await signOut()
  expect(fetcher.mock.calls.map(([url]) => url)).toEqual([
    '/api/v1/auth/logout', '/api/v1/auth/refresh', '/api/v1/auth/logout',
  ])
  expect(new Headers(fetcher.mock.calls[2]?.[1]?.headers).get('Authorization')).toBe('Bearer fresh')
  expect(useSession().current).toBeUndefined()
})

test('本人角色变更同步会话，重置本人密码后清空身份', async () => {
  const store = useSession()
  store.reset(auth)
  store.select(['library'])
  fetcher.mockResolvedValueOnce(Response.json({ ...auth.user, role: 'user' }))
    .mockResolvedValueOnce(empty())
  await updateUser(auth.user.id, { role: 'user' })
  expect(store.current?.user.role).toBe('user')
  expect(store.scope).toEqual([])
  store.reset(auth)
  await resetPassword(auth.user.id, 'new-password-demo')
  expect(store.current).toBeUndefined()
})
