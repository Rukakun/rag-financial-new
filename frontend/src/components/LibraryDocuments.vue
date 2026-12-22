<script setup lang="ts">
import { onMounted, shallowRef } from 'vue'
import { listDocuments, type LibraryDocument, type Subject } from '../api/libraryAccess'
import PermissionEditor from './PermissionEditor.vue'
import WorkPagination from './WorkPagination.vue'
import { usePagedRows } from './usePagedRows'

const props = defineProps<{ kbId: string; editable: boolean; subjects: (Subject & { label: string })[] }>()
const selected = shallowRef<LibraryDocument>()
const { items, total, offset, loading, error, load } = usePagedRows((next, signal) => listDocuments(props.kbId, next, signal))
onMounted(() => load(0))

function page(next = offset.value) {
  selected.value = undefined
  void load(next)
}
</script>

<template>
  <div class="library-documents">
    <div class="section-heading">
      <h3>文档</h3><button class="action" type="button" :disabled="loading" @click="page()">重新读取文档</button>
    </div>
    <p v-if="error" class="form-error work-banner" role="alert">{{ error }}</p>
    <p v-else-if="loading" class="empty-row" role="status">正在读取文档…</p>
    <p v-else-if="!items.length" class="empty-row">此知识库暂无可见文档。</p>
    <div v-else class="table-scroll">
      <table class="work-table" aria-label="文档列表">
        <thead><tr><th>文件名</th><th>状态</th><th>操作</th></tr></thead>
        <tbody><tr v-for="item in items" :key="item.document_id">
          <td>{{ item.filename }}</td><td>{{ item.status === 'READY' ? '可检索' : item.status }}</td>
          <td><button type="button" class="action" @click="selected = item">查看详情</button></td>
        </tr></tbody>
      </table>
    </div>
    <WorkPagination :offset="offset" :total="total" :loading="loading" @page="page" />
    <section v-if="selected" :key="selected.document_id" class="detail-box" aria-label="文档详情">
      <div class="section-heading"><h3>{{ selected.filename }}</h3><button class="action" type="button" @click="selected = undefined">关闭详情</button></div>
      <p class="detail-summary">文档 ID {{ selected.document_id }}</p>
      <PermissionEditor v-if="editable && selected.status === 'READY'" :kb-id="kbId" :document-id="selected.document_id" :subjects="subjects" />
      <p v-else-if="editable" class="muted">文档发布后可设置访问权限。</p>
    </section>
  </div>
</template>
