<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { listDocuments, type Subject } from '../api/libraryAccess'
import DocumentDetails from './knowledge/DocumentDetails.vue'
import DocumentUpload from './knowledge/DocumentUpload.vue'
import { documentStatus, inProgress, parserName } from './knowledge/knowledgeText'
import WorkPagination from './WorkPagination.vue'
import { usePagedRows } from './usePagedRows'

const props = defineProps<{
  kbId: string; editable: boolean; canManage: boolean; graphEnabled: boolean; subjects: (Subject & { label: string })[]
}>()
const selected = ref('')
const { items, total, offset, loading, error, load } = usePagedRows((next, signal) => listDocuments(props.kbId, next, signal))
onMounted(() => load(0))

function page(next = offset.value) {
  selected.value = ''
  void load(next)
}

watch([items, loading], ([rows, pending], _, cleanup) => {
  if (pending || !props.canManage || !rows.some(row => inProgress(row.status))) return
  const timer = setTimeout(() => void load(offset.value, true), 1500)
  cleanup(() => clearTimeout(timer))
})
</script>

<template>
  <div class="library-documents">
    <div class="section-heading">
      <h3>文档</h3><button class="action" type="button" :disabled="loading" @click="page()">重新读取文档</button>
    </div>
    <DocumentUpload v-if="canManage" :kb-id="kbId" :graph-enabled="graphEnabled" @uploaded="load(0)" @open="selected = $event" />
    <p v-if="error" class="form-error work-banner" role="alert">{{ error }}</p>
    <p v-else-if="loading && !items.length" class="empty-row" role="status">正在读取文档…</p>
    <p v-else-if="!items.length" class="empty-row">此知识库暂无可见文档。</p>
    <div v-else class="table-scroll">
      <table class="work-table" aria-label="文档列表">
        <thead><tr><th>文件名</th><th>状态</th><th>解析器</th><th>切片</th><th>操作</th></tr></thead>
        <tbody><tr v-for="item in items" :key="item.document_id">
          <td>{{ item.filename }}</td>
          <td><span class="document-status" :data-status="item.status">{{ documentStatus(item.status) }}</span>
            <small v-if="item.warnings.length" class="document-warning">{{ item.warnings.length }} 条加工告警</small>
          </td>
          <td>{{ parserName(item.parser) }}</td>
          <td>{{ item.status === 'READY' ? item.chunk_count : '—' }}</td>
          <td><button type="button" class="action" @click="selected = item.document_id">查看详情</button></td>
        </tr></tbody>
      </table>
    </div>
    <WorkPagination :offset="offset" :total="total" :loading="loading" @page="page" />
    <DocumentDetails v-if="selected" :key="selected" :id="selected" :kb-id="kbId" :can-manage="canManage"
      :editable="editable" :subjects="subjects" @close="selected = ''" @changed="load(offset, true)" />
  </div>
</template>
