import type { Router } from 'vue-router'
import { useSession } from '../stores/session'
import type { User } from '../types/api'

/** 匹配 Vue Router 默认的大小写和尾斜杠行为，未知角色不开放管理入口。 */
export function allowed(path: string, role?: User['role']) {
  const key = path.toLowerCase().replace(/\/$/, '')
  if (key === '/admin') return role === 'system_admin'
  if (key === '/experiments') return role === 'knowledge_admin' || role === 'system_admin'
  return !!role
}

export function protect(router: Router) {
  router.beforeEach(async to => {
    const session = useSession()
    if (to.meta.public) return to.path.toLowerCase().replace(/\/$/, '') === '/login' && session.current
      ? '/chat' : true
    if (!session.current) {
      try { await session.renew() }
      catch { return '/login' }
    }
    const user = session.current?.user
    if (!user) return '/login'
    return allowed(to.path, user.role) || '/chat'
  })
}
