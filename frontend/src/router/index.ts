import { createRouter, createWebHistory } from 'vue-router'
import Preview from '../views/Preview.vue'
import Entry from '../views/Entry.vue'
import { protect } from './guard'

/** 仅控制入口可见性，资源权限由后端逐请求判定。 */
export const pages = [
  { path: '/chat', title: '智能问答' },
  { path: '/knowledge', title: '知识库' },
  { path: '/experiments', title: '检索实验台' },
  { path: '/admin', title: '系统管理' },
  { path: '/profile', title: '个人中心' },
]

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', component: Preview, meta: { public: true } },
    { path: '/login', component: Entry, meta: { public: true, title: '登录' } },
    ...pages.map(page => ({ path: page.path, component: Entry, meta: { title: page.title } })),
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})
protect(router)
