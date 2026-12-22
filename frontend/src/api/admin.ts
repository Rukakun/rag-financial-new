import { useSession } from '../stores/session'
import type { User } from '../types/api'
import { json } from './http'

export interface Page<T> { items: T[]; total: number }
export interface Group { id: string; name: string }
export interface NewUser { username: string; password: string; role: User['role'] }
export type UserChanges = Partial<Pick<User, 'role' | 'enabled' | 'group_ids'>>
export interface AuditEvent {
  user_id: string | null
  action: string
  object_ids: string[]
  status: number
  time: string
  trace_id: string
}
export interface AuditFilters { user_id?: string; action?: string; since?: string; until?: string; trace_id?: string }
export const PAGE_SIZE = 20

export function withQuery(path: string, values: Record<string, string | number | undefined>) {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(values)) {
    if (value !== undefined && value !== '') query.set(key, String(value))
  }
  return query.size ? `${path}?${query}` : path
}

export async function read<T>(path: string, signal: AbortSignal) {
  const result = await json<T>(path, { signal })
  if (result === undefined) throw new Error('接口响应为空。')
  return result
}

export function listUsers(offset: number, signal: AbortSignal, limit = PAGE_SIZE) {
  return read<Page<User>>(withQuery('/users', { offset, limit }), signal)
}

export function listGroups(offset: number, signal: AbortSignal, limit = PAGE_SIZE) {
  return read<Page<Group>>(withQuery('/groups', { offset, limit }), signal)
}

/** 主体选择器读取全部分页，避免把后续页的既有成员从保存结果中漏掉。 */
export async function allPages<T>(fetchPage: (offset: number, signal: AbortSignal, limit: number) => Promise<Page<T>>,
  signal: AbortSignal) {
  const items: T[] = []
  for (let offset = 0; ; ) {
    const page = await fetchPage(offset, signal, 100)
    items.push(...page.items)
    offset += page.items.length
    if (offset >= page.total || !page.items.length) return items
  }
}

export function createUser(body: NewUser) {
  return json<User>('/users', { method: 'POST', body })
}

export async function updateUser(id: string, body: UserChanges) {
  const user = await json<User>('/users/' + encodeURIComponent(id), { method: 'PATCH', body })
  if (user) useSession().updateUser(user)
  return user
}

export async function resetPassword(id: string, new_password: string) {
  const session = useSession()
  const identity = session.identitySignal()
  await json('/users/' + encodeURIComponent(id) + '/password', { method: 'PUT', body: { new_password } })
  if (!identity.aborted && session.current?.user.id === id) session.reset()
}

export function saveGroup(name: string, id?: string) {
  return json<Group>(id ? '/groups/' + encodeURIComponent(id) : '/groups', {
    method: id ? 'PATCH' : 'POST', body: { name },
  })
}

export async function deleteGroup(id: string) {
  await json('/groups/' + encodeURIComponent(id), { method: 'DELETE' })
  const session = useSession()
  const user = session.current?.user
  if (user?.group_ids.includes(id)) session.updateUser({ ...user, group_ids: user.group_ids.filter(group => group !== id) })
}

export function listAudit(filters: AuditFilters, offset: number, signal: AbortSignal) {
  return read<Page<AuditEvent>>(withQuery('/audit-events', { ...filters, offset, limit: PAGE_SIZE }), signal)
}
