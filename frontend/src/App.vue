<script setup lang="ts">
import { computed, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useSession } from './stores/session'
import { pages } from './router'
import { allowed } from './router/guard'

const route = useRoute()
const router = useRouter()
const session = useSession()
const role = computed(() => session.current?.user.role)
const links = computed(() => pages.filter(page => allowed(page.path, role.value)))
const visible = computed(() => route.meta.public || allowed(route.path, role.value))
const viewKey = computed(() => {
  const user = session.current?.user
  return route.meta.public || !user ? route.path : JSON.stringify([
    route.path, user.id, user.role, [...user.group_ids].sort(),
  ])
})
watch(role, value => {
  if (route.meta.public) return
  if (!value) void router.replace('/login')
  else if (!allowed(route.path, value)) void router.replace('/chat')
})
</script>

<template>
  <header class="mast">
    <RouterLink class="brand" to="/">
      <svg width="32" height="32" viewBox="0 0 32 32" aria-hidden="true">
        <path fill="#69dac5" d="M2 5l12 5v19L2 24zm28-3L18 7v22l12-5z"/>
        <path fill="#18334b" d="M21 11l9-4v3l-9 4zm0 6 9-4v3l-9 4z"/>
      </svg>金融知识库
    </RouterLink>
    <nav v-if="role">
      <RouterLink v-for="page in links"
        :key="page.path" :to="page.path">{{ page.title }}</RouterLink>
    </nav>
    <template v-else>
      <span class="context">智能问答</span>
      <RouterLink class="account" :to="route.path === '/' ? '/login' : '/'">
        {{ route.path === '/' ? '登录' : '返回预览' }}
      </RouterLink>
    </template>
  </header>
  <RouterView v-if="visible" :key="viewKey" />
</template>
