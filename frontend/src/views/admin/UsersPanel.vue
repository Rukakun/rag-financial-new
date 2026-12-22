<script setup lang="ts">
import { onMounted, ref, shallowRef } from 'vue'
import { listUsers } from '../../api/admin'
import WorkPagination from '../../components/WorkPagination.vue'
import { usePagedRows } from '../../components/usePagedRows'
import type { User } from '../../types/api'
import { roleNames } from '../accountText'
import UserEditor from './UserEditor.vue'

interface Editor { reset: boolean; target?: User }
const { items, total, offset, loading, error, load } = usePagedRows(listUsers)
const editor = shallowRef<Editor>()
const busy = ref(false)
const notice = ref('')
onMounted(() => load(0))

function edit(next?: Editor) {
  notice.value = ''
  editor.value = next
}

function saved(created?: User) {
  notice.value = created ? `账号「${created.username}」已创建。` : editor.value?.reset ? '密码已重置。' : '账号已更新。'
  editor.value = created ? { reset: false, target: created } : undefined
  void load()
}
</script>

<template>
  <section class="work-panel" aria-labelledby="users-title">
    <div class="section-heading">
      <h2 id="users-title">账号</h2>
      <button type="button" class="action primary" :disabled="busy" @click="edit({ reset: false })">创建账号</button>
    </div>
    <p v-if="notice" class="form-notice work-banner" role="status">{{ notice }}</p>
    <UserEditor v-if="editor" :key="`${editor.target?.id ?? 'new'}-${editor.reset}`" :target="editor.target"
      :reset="editor.reset" @saved="saved" @cancel="edit()" @pending="busy = $event" />
    <p v-if="error" class="form-error work-banner" role="alert">{{ error }} <button type="button" class="text-action" @click="load()">重试</button></p>
    <p v-else-if="loading" class="empty-row" role="status">正在读取账号…</p>
    <p v-else-if="!items.length" class="empty-row">暂无账号</p>
    <div v-else class="table-scroll">
      <table class="work-table" aria-label="账号列表">
        <thead><tr><th>账号</th><th>角色</th><th>状态</th><th>用户组</th><th>操作</th></tr></thead>
        <tbody>
          <tr v-for="user in items" :key="user.id">
            <td :title="user.id">{{ user.username }}</td><td>{{ roleNames[user.role] }}</td>
            <td>{{ user.enabled ? '启用' : '已停用' }}</td><td>{{ user.group_ids.length }} 个</td>
            <td><div class="row-actions">
              <button type="button" class="action" :disabled="busy" @click="edit({ reset: false, target: user })">编辑</button>
              <button type="button" class="action" :disabled="busy" @click="edit({ reset: true, target: user })">重置密码</button>
            </div></td>
          </tr>
        </tbody>
      </table>
    </div>
    <WorkPagination :offset="offset" :total="total" :loading="loading || busy" @page="load" />
  </section>
</template>
