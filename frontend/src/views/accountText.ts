import { ApiError } from '../api/transport'
import type { User } from '../types/api'

export const roleNames: Record<User['role'], string> = {
  user: '普通用户', knowledge_admin: '知识库管理员', system_admin: '系统管理员',
}

export function failure(error: unknown, message?: string) {
  if (error instanceof ApiError) {
    const text = message ?? error.message
    return error.traceId ? `${text}（Trace ID ${error.traceId}）` : text
  }
  return message ?? '操作失败，请检查连接后重试。'
}

export function validNewPassword(password: string) {
  const length = Array.from(password).length
  return length >= 12 && length <= 128
}
