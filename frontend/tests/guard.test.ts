/** 内存路由模拟直达链接与身份恢复。 */
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { afterEach, expect, test, vi } from 'vitest'
import { protect } from '../src/router/guard'
import { useSession } from '../src/stores/session'

function setup() {
  setActivePinia(createPinia())
  const router = createRouter({
    history: createMemoryHistory(),
    routes: ['/admin', '/chat', '/experiments', '/login'].map(path => ({
      path, component: {}, meta: { public: path === '/login' },
    })),
  })
  protect(router)
  return router
}

afterEach(() => { vi.unstubAllGlobals() })

test('无有效凭据只刷新一次，进入登录页', async () => {
  const router = setup()
  const fetcher = vi.fn().mockResolvedValue(new Response(null, { status: 401 }))
  vi.stubGlobal('fetch', fetcher)
  await router.push('/admin')
  expect(router.currentRoute.value.path).toBe('/login')
  expect(fetcher).toHaveBeenCalledOnce()
})

test.each([
  ['user', '/ADMIN/', '/chat'],
  ['user', '/experiments', '/chat'],
  ['knowledge_admin', '/admin', '/chat'],
  ['knowledge_admin', '/experiments', '/experiments'],
  ['system_admin', '/admin', '/admin'],
] as const)('%s 直达 %s 后进入 %s', async (role, path, expected) => {
  const router = setup()
  useSession().reset({ access_token: 'demo', token_type: 'bearer',
    user: { id: '1', username: 'demo', role, enabled: true, group_ids: [] } })
  await router.push(path)
  expect(router.currentRoute.value.path).toBe(expected)
})
