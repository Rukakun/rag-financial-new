<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import { deleteGroup, listGroups, saveGroup } from '../../api/admin'
import WorkPagination from '../../components/WorkPagination.vue'
import { usePagedRows } from '../../components/usePagedRows'
import { failure } from '../accountText'

interface Editor { id?: string; name: string; remove?: boolean }
const { items, total, offset, loading, error, load } = usePagedRows(listGroups)
const editor = shallowRef<Editor>()
const name = ref('')
const busy = ref(false)
const notice = ref('')
const submitError = ref('')
let mounted = true
onMounted(() => load(0))
onBeforeUnmount(() => { mounted = false })

function edit(next?: Editor) {
  editor.value = next
  name.value = next?.name ?? ''
  submitError.value = ''
  notice.value = ''
}

async function submit() {
  const target = editor.value
  if (!target || busy.value || (!target.remove && !name.value.trim())) return
  busy.value = true
  submitError.value = ''
  try {
    if (target.remove && target.id) await deleteGroup(target.id)
    else await saveGroup(name.value.trim(), target.id)
    if (!mounted) return
    edit()
    notice.value = target.remove ? '用户组已删除。' : target.id ? '用户组已改名。' : '用户组已创建。'
    await load()
  } catch (cause) {
    if (mounted) submitError.value = failure(cause)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="work-panel" aria-labelledby="groups-title">
    <div class="section-heading">
      <h2 id="groups-title">用户组</h2>
      <button class="action primary" type="button" :disabled="busy" @click="edit({ name: '' })">创建用户组</button>
    </div>
    <p v-if="notice" class="form-notice work-banner" role="status">{{ notice }}</p>
    <section v-if="editor" class="detail-box" aria-labelledby="group-editor-title">
      <h3 id="group-editor-title">{{ editor.remove ? '删除用户组' : editor.id ? '用户组改名' : '创建用户组' }}</h3>
      <p v-if="editor.remove">删除「{{ editor.name }}」将移除该组的成员关系、库授权和文档允许名单条目。</p>
      <form class="form-stack" @submit.prevent="submit">
        <fieldset class="form-stack" :disabled="busy">
          <label v-if="!editor.remove">组名<input v-model="name" maxlength="128" required /></label>
          <p v-if="submitError" class="form-error" role="alert">{{ submitError }}</p>
          <div class="row-actions">
            <button type="submit" class="action" :class="editor.remove ? 'danger' : 'primary'">{{ editor.remove ? '确认删除' : '保存用户组' }}</button>
            <button type="button" class="action" @click="edit()">取消</button>
          </div>
        </fieldset>
      </form>
    </section>
    <p v-if="error" class="form-error work-banner" role="alert">{{ error }} <button type="button" class="text-action" @click="load()">重试</button></p>
    <p v-else-if="loading" class="empty-row" role="status">正在读取用户组…</p>
    <p v-else-if="!items.length" class="empty-row">暂无用户组</p>
    <div v-else class="table-scroll">
      <table class="work-table" aria-label="用户组列表">
        <thead><tr><th>组名</th><th>组 ID</th><th>操作</th></tr></thead>
        <tbody>
          <tr v-for="group in items" :key="group.id">
            <td>{{ group.name }}</td><td>{{ group.id }}</td>
            <td><div class="row-actions">
              <button type="button" class="action" :disabled="busy" @click="edit(group)">改名</button>
              <button type="button" class="action danger" :disabled="busy" @click="edit({ ...group, remove: true })">删除</button>
            </div></td>
          </tr>
        </tbody>
      </table>
    </div>
    <WorkPagination :offset="offset" :total="total" :loading="loading || busy" @page="load" />
  </section>
</template>
