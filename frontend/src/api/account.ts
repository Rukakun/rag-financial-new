import { useSession } from '../stores/session'
import type { User } from '../types/api'
import { login } from './auth'
import { json } from './http'
import { ApiError } from './transport'

/** 登录成功后才替换内存身份，丢弃已离开登录页的响应。 */
export async function signIn(username: string, password: string, signal: AbortSignal) {
  const store = useSession()
  const active = AbortSignal.any([signal, store.identitySignal()])
  const next = await login(username, password, active)
  active.throwIfAborted()
  store.reset(next)
}

export async function loadProfile(signal: AbortSignal) {
  const user = await json<User>('/auth/me', { signal })
  if (!user) throw new Error('本人资料响应为空。')
  useSession().updateUser(user)
}

export async function signOut() {
  const store = useSession()
  const identity = store.identitySignal()
  await json('/auth/logout', { method: 'POST' })
  if (!identity.aborted) store.reset()
}

export async function changePassword(old_password: string, new_password: string) {
  const store = useSession()
  const identity = store.identitySignal()
  try {
    await json('/auth/password', { method: 'PUT', body: { old_password, new_password } })
  } catch (error) {
    if (!identity.aborted && error instanceof ApiError && error.status === 409) store.reset()
    throw error
  }
  if (!identity.aborted) store.reset()
}
