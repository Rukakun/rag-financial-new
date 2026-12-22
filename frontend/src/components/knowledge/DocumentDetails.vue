<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import { deleteDocument, readDocument } from '../../api/knowledge'
import type { LibraryDocument, Subject } from '../../api/libraryAccess'
import { ApiError } from '../../api/transport'
import { failure } from '../../views/accountText'
import PermissionEditor from '../PermissionEditor.vue'
import ReindexDocument from './ReindexDocument.vue'
import DocumentSources from './DocumentSources.vue'
import DocumentTask from './DocumentTask.vue'
import { documentStatus, parserName, warningText } from './knowledgeText'

const props = defineProps<{
  kbId: string; id: string; canManage: boolean; editable: boolean; subjects: (Subject & { label: string })[]
}>()
const emit = defineEmits<{ close: []; changed: [] }>()
const dialog = ref<HTMLDialogElement>()
const doc = shallowRef<LibraryDocument>()
const loading = ref(false)
const removing = ref(false)
const rebuilding = ref('')
const retryDelete = ref(false)
const error = ref('')
const deleteError = ref('')
const lifetime = new AbortController()

async function refresh() {
  if (loading.value || removing.value || retryDelete.value) return
  loading.value = true
  error.value = ''
  try {
    doc.value = await readDocument(props.kbId, props.id, lifetime.signal)
  } catch (cause) {
    if (!lifetime.signal.aborted) {
      doc.value = undefined
      error.value = failure(cause)
    }
  } finally {
    loading.value = false
  }
}

function taskChanged() {
  void refresh()
  emit('changed')
}

async function remove() {
  if (!props.canManage || removing.value || loading.value) return
  if (!retryDelete.value && (!doc.value || !window.confirm(
    `删除「${doc.value.filename}」及其切片和索引？已有来源引用将失效，删除后无法恢复。`,
  ))) return
  removing.value = true
  doc.value = undefined
  deleteError.value = ''
  try {
    await deleteDocument(props.kbId, props.id, lifetime.signal)
    emit('changed')
    emit('close')
  } catch (cause) {
    if (lifetime.signal.aborted) return
    deleteError.value = failure(cause)
    retryDelete.value = cause instanceof ApiError && cause.code === 'DEPENDENCY_UNAVAILABLE'
    emit('changed')
  } finally {
    removing.value = false
  }
  if (!retryDelete.value && !lifetime.signal.aborted && deleteError.value) void refresh()
}

onMounted(() => {
  dialog.value?.showModal()
  void refresh()
})
onBeforeUnmount(() => lifetime.abort())
</script>

<template>
  <dialog ref="dialog" class="knowledge-dialog" aria-labelledby="document-detail-title" @close="$emit('close')">
    <header class="section-heading document-dialog-heading">
      <h2 id="document-detail-title">{{ doc?.filename || '文档详情' }}</h2>
      <button class="action" type="button" autofocus @click="$emit('close')">关闭详情</button>
    </header>
    <div class="document-dialog-body">
      <p v-if="error" class="form-error" role="alert">{{ error }} <button class="text-action" type="button" @click="refresh">重试详情</button></p>
      <p v-if="deleteError" class="form-error" role="alert">{{ deleteError }}
        <button v-if="retryDelete" class="text-action" type="button" :disabled="removing" @click="remove">重试清理文档</button>
      </p>
      <p v-if="loading && !doc" class="empty-row" role="status">正在读取详情…</p>
      <p v-if="removing" class="empty-row" role="status">正在清理文档…</p>
      <template v-if="doc">
        <dl class="knowledge-facts">
          <div><dt>文档状态</dt><dd>{{ documentStatus(doc.status) }}</dd></div>
          <div><dt>解析器</dt><dd>{{ parserName(doc.parser) }}</dd></div>
          <div v-if="doc.company"><dt>主体</dt><dd>{{ doc.company }}</dd></div>
          <div v-if="doc.ticker"><dt>证券代码</dt><dd>{{ doc.ticker }}</dd></div>
          <div v-if="doc.aliases?.length"><dt>别名</dt><dd>{{ doc.aliases.join('、') }}</dd></div>
          <div v-if="doc.metadata_sources?.length"><dt>识别来源</dt><dd>{{ doc.metadata_sources.join(' / ') }}</dd></div>
          <div v-if="doc.status === 'READY'"><dt>已核验索引</dt>
            <dd>{{ doc.index_kind === 'financial_v2' ? '主体与切片 · Dense + Sparse + BM25'
              : doc.index_kind === 'bge_m3' ? '切片 · Dense + Sparse + BM25' : '旧版 · Dense' }}</dd>
          </div>
          <div v-if="doc.year"><dt>年度</dt><dd>{{ doc.year }}</dd></div>
          <div v-if="doc.document_type"><dt>文档类型</dt><dd>{{ doc.document_type }}</dd></div>
          <div v-if="canManage && doc.status === 'READY'"><dt>图谱</dt><dd>{{ doc.graph_ready ? '已就绪' : '未就绪' }}</dd></div>
        </dl>
        <p v-if="doc.error_code && !(canManage && doc.task_id)" class="form-error">错误代码 {{ doc.error_code }}</p>
        <ul v-if="doc.warnings.length" class="knowledge-warnings" aria-label="文档加工告警">
          <li v-for="warning in doc.warnings" :key="warning">{{ warningText(warning) }}</li>
        </ul>
        <ReindexDocument v-if="canManage && doc.status === 'READY' && !doc.graph_ready" :doc="doc" :key="doc.task_id ?? doc.document_id"
          @queued="rebuilding = $event" />
        <DocumentTask v-if="canManage && (rebuilding || doc.rebuild_task_id)" :key="rebuilding || doc.rebuild_task_id"
          :task-id="rebuilding || doc.rebuild_task_id!" :show-warnings="true" @changed="taskChanged" />
        <DocumentTask v-else-if="canManage && doc.task_id" :key="doc.task_id" :task-id="doc.task_id"
          :show-warnings="!doc.warnings.length" @changed="taskChanged" />
        <DocumentSources :key="doc.task_id ?? doc.document_id" v-if="doc.status === 'READY'" :doc="doc" :can-manage="canManage" />
        <PermissionEditor v-if="editable && doc.status === 'READY'" :kb-id="kbId" :document-id="id" :subjects="subjects" />
        <button v-if="canManage" class="action danger document-delete" type="button" :disabled="loading" @click="remove">删除文档</button>
      </template>
    </div>
  </dialog>
</template>
