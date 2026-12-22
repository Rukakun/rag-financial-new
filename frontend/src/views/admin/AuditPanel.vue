<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, shallowRef } from 'vue'
import { allPages, listAudit, listUsers, type AuditFilters } from '../../api/admin'
import WorkPagination from '../../components/WorkPagination.vue'
import { usePagedRows } from '../../components/usePagedRows'
import type { User } from '../../types/api'

const draft = reactive({ user_id: '', action: '', trace_id: '', since: '', until: '' })
const filters = shallowRef<AuditFilters>({})
const { items, total, offset, loading, error, load } = usePagedRows((start, signal) => listAudit(filters.value, start, signal))
const validation = ref('')
const users = shallowRef<User[]>([])
const actorNames = computed(() => new Map(users.value.map(user => [user.id, user.username])))
const active = new AbortController()
const actionNames: Record<string, string> = {
  login: '登录', refresh: '刷新会话', logout: '退出', change_password: '修改密码',
  create_user: '创建账号', update_user: '更新账号', reset_password: '重置密码',
  create_group: '创建组', rename_group: '用户组改名', delete_group: '删除组',
  replace_grants: '更新库授权', replace_document_rule: '更新文档权限',
  create_library: '创建知识库', update_library: '更新知识库', delete_library: '删除知识库',
  upload_document: '上传文件', delete_document: '删除文档', read_original: '读取原件',
  read_asset: '读取图表', run_experiment: '检索实验', ask_stream: '流式问答', query_documents: '文档问答',
}
const formatTime = new Intl.DateTimeFormat('zh-CN', { dateStyle: 'short', timeStyle: 'medium', hour12: false })

onBeforeUnmount(() => active.abort())
onMounted(async () => {
  void load(0)
  // 人员名称用于辨认，目录不可用时仍可通过人员 ID 查询审计。
  try { users.value = await allPages(listUsers, active.signal) }
  catch { users.value = [] }
})

function search() {
  validation.value = ''
  const since = draft.since ? new Date(draft.since) : undefined
  const until = draft.until ? new Date(draft.until) : undefined
  if (since && until && since > until) {
    validation.value = '起始时间不得晚于结束时间。'
    return
  }
  filters.value = {
    user_id: draft.user_id.trim(), action: draft.action.trim(), trace_id: draft.trace_id.trim(),
    since: since?.toISOString(), until: until?.toISOString(),
  }
  void load(0)
}

function clear() {
  Object.assign(draft, { user_id: '', action: '', trace_id: '', since: '', until: '' })
  search()
}
</script>

<template>
  <section class="work-panel" aria-labelledby="audit-title">
    <h2 id="audit-title">操作审计</h2>
    <form class="form-stack" @submit.prevent="search">
      <div class="form-grid">
        <label>人员 ID<input v-model="draft.user_id" list="audit-users" maxlength="128" /></label>
        <datalist id="audit-users"><option v-for="user in users" :key="user.id" :value="user.id">{{ user.username }}</option></datalist>
        <label>操作<input v-model="draft.action" list="audit-actions" maxlength="128" /></label>
        <datalist id="audit-actions"><option v-for="(label, key) in actionNames" :key="key" :value="key">{{ label }}</option></datalist>
        <label>Trace ID<input v-model="draft.trace_id" maxlength="128" /></label>
        <label>起始时间<input v-model="draft.since" type="datetime-local" /></label>
        <label>结束时间<input v-model="draft.until" type="datetime-local" /></label>
      </div>
      <p v-if="validation" class="form-error" role="alert">{{ validation }}</p>
      <div class="row-actions"><button class="action primary" type="submit">查询</button><button class="action" type="button" @click="clear">清空筛选</button></div>
    </form>
    <p v-if="error" class="form-error work-banner" role="alert">{{ error }} <button class="text-action" type="button" @click="load()">重试</button></p>
    <p v-else-if="loading" class="empty-row" role="status">正在读取审计记录…</p>
    <p v-else-if="!items.length" class="empty-row">没有匹配的审计记录。</p>
    <div v-else class="table-scroll">
      <table class="work-table" aria-label="审计记录">
        <thead><tr><th>时间（本机）</th><th>人员</th><th>操作</th><th>对象 ID</th><th>HTTP 状态</th><th>Trace ID</th></tr></thead>
        <tbody>
          <tr v-for="(item, index) in items" :key="`${item.trace_id}-${index}`">
            <td><time :datetime="item.time">{{ formatTime.format(new Date(item.time)) }}</time></td>
            <td :title="item.user_id ?? ''">{{ item.user_id ? actorNames.get(item.user_id) ?? item.user_id : '匿名' }}</td>
            <td :title="item.action">{{ actionNames[item.action] ?? item.action }}</td>
            <td>{{ item.object_ids.join('、') || '—' }}</td><td>{{ item.status }}</td><td>{{ item.trace_id }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <WorkPagination :offset="offset" :total="total" :loading="loading" @page="load" />
  </section>
</template>
