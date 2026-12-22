import type { Session } from '../types/api'
import { send, readJson } from './transport'

/** 身份入口不参与 401 重试，刷新 Cookie 由浏览器管理。 */
export async function refresh(signal: AbortSignal) {
  const response = await send('/auth/refresh', { method: 'POST', signal })
  const session = await readJson<Session>(response)
  if (!session?.access_token || !session.user?.enabled || !session.user.id) {
    throw new Error('登录状态无效')
  }
  return session
}
