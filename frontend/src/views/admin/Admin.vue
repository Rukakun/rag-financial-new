<script setup lang="ts">
import { shallowRef } from 'vue'
import LibraryAccess from '../../components/LibraryAccess.vue'
import AuditPanel from './AuditPanel.vue'
import GroupsPanel from './GroupsPanel.vue'
import UsersPanel from './UsersPanel.vue'

const tabs = [
  { label: '账号', component: UsersPanel },
  { label: '用户组', component: GroupsPanel },
  { label: '授权', component: LibraryAccess },
  { label: '操作审计', component: AuditPanel },
]
const active = shallowRef(tabs[0])
</script>

<template>
  <main class="work-page">
    <div class="page-heading"><h1>系统管理</h1></div>
    <nav class="admin-tabs" aria-label="系统管理导航">
      <button v-for="tab in tabs" :key="tab.label" type="button" :aria-pressed="active === tab" @click="active = tab">{{ tab.label }}</button>
    </nav>
    <component :is="active.component" />
  </main>
</template>
