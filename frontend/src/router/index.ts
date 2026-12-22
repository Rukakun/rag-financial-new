import { createRouter, createWebHistory } from 'vue-router'
import Preview from '../views/Preview.vue'
import Chat from '../views/Chat.vue'
import Experiments from '../views/Experiments.vue'
import Login from '../views/Login.vue'
import Profile from '../views/Profile.vue'
import Knowledge from '../views/Knowledge.vue'
import Admin from '../views/admin/Admin.vue'
import { protect } from './guard'

/** 仅控制入口可见性，资源权限由后端逐请求判定。 */
export const pages = [
  { path: '/chat', title: '智能问答', component: Chat },
  { path: '/knowledge', title: '知识库', component: Knowledge },
  { path: '/experiments', title: '检索实验台', component: Experiments },
  { path: '/admin', title: '系统管理', component: Admin },
  { path: '/profile', title: '个人中心', component: Profile },
]

export const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', component: Preview, meta: { public: true } },
    { path: '/login', component: Login, meta: { public: true, title: '登录' } },
    ...pages.map(page => ({ path: page.path, component: page.component, meta: { title: page.title } })),
    { path: '/:pathMatch(.*)*', redirect: '/' },
  ],
})
protect(router)
