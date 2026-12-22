import type { Session } from '../types/api'
import { send, readJson } from './transport'

async function readSession(response: Response) {
  const session = await readJson<Session>(response)
  if (!session?.access_token || !session.user?.enabled || !session.user.id) {
    throw new Error('登录状态无效')
  }
  return session
}

/** 身份入口不参与 401 重试，刷新 Cookie 由浏览器管理。 */
export async function refresh(signal: AbortSignal) {
  return readSession(await send('/auth/refresh', { method: 'POST', signal }))
}

export async function login(username: string, password: string, signal: AbortSignal) {
  return readSession(await send('/auth/login', {
    method: 'POST', signal, headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  }))
}
