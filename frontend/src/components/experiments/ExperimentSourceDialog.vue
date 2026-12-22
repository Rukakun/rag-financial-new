<script setup lang="ts">
import { nextTick, onBeforeUnmount, ref, shallowRef } from 'vue'
import type { Citation } from '../../api/conversations'
import type { ExperimentHit, GraphEdge } from '../../api/experiments'
import { readChunk, readDocument } from '../../api/knowledge'
import { failure } from '../../views/accountText'
import SourceEvidence from '../knowledge/SourceEvidence.vue'
import { hitName } from './experimentText'

const dialog = ref<HTMLDialogElement>()
const source = shallowRef<Citation>()
const error = ref('')
const loading = ref(false)
let active: AbortController | undefined

function clear() {
  active?.abort()
  source.value = undefined
  error.value = ''
  loading.value = false
}

function close() {
  clear()
  dialog.value?.close()
}

async function open(hit: ExperimentHit) {
  clear()
  source.value = {
    n: hit.rank, title: hitName(hit), locator: hit.locator, url: hit.url, published_at: hit.published_at,
    kind: hit.locator?.asset_id ? 'figure' : hit.locator ? 'text' : 'web', available: true,
  }
  await nextTick()
  if (source.value && !dialog.value?.open) dialog.value?.showModal()
}

/** 图谱边的复合键按库、文档和切片编码，预览前重新走文档权限接口。 */
async function openEdge(edge: GraphEdge, kbIds: string[]) {
  clear()
  active = new AbortController()
  const { signal } = active
  loading.value = true
  dialog.value?.showModal()
  try {
    const [kbId, documentId, chunkId, extra] = edge.key.split('/').map(decodeURIComponent)
    if (!kbId || !kbIds.includes(kbId) || !documentId || !chunkId || extra !== undefined) throw new Error('来源标识无效')
    const [document, chunk] = await Promise.all([
      readDocument(kbId, documentId, signal), readChunk(kbId, documentId, chunkId, signal),
    ])
    if (signal.aborted) return
    if (!chunk) { error.value = '关系来源已失效。'; return }
    source.value = { n: 1, kind: chunk.asset_id ? 'figure' : 'text', title: document.filename, available: true,
      url: null, published_at: null, locator: { ...chunk, page: chunk.page ?? null, section: chunk.section ?? null,
        asset_id: chunk.asset_id ?? null, filename: document.filename, document_id: documentId, knowledge_base_id: kbId } }
  } catch (cause) {
    if (!signal.aborted) error.value = failure(cause, '关系来源不可用。')
  } finally { if (!signal.aborted) loading.value = false }
}

onBeforeUnmount(clear)
defineExpose({ open, openEdge, close })
</script>

<template>
  <dialog ref="dialog" class="experiment-source" aria-label="检索结果来源" @close="!dialog?.open && clear()">
    <SourceEvidence v-if="source" :source="source" :numbered="false" @close="close" />
    <template v-else>
      <div class="section-heading"><h3>关系来源</h3><button class="text-action" type="button" @click="close">关闭来源</button></div>
      <p v-if="loading" role="status">正在读取关系来源…</p>
      <p v-if="error" class="form-error" role="alert">{{ error }}</p>
    </template>
  </dialog>
</template>
