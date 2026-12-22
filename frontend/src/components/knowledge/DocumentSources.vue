<script setup lang="ts">
import { nextTick, onMounted, ref, shallowRef } from 'vue'
import { isPdf, listChunks, type Chunk } from '../../api/knowledge'
import type { LibraryDocument } from '../../api/libraryAccess'
import WorkPagination from '../WorkPagination.vue'
import { usePagedRows } from '../usePagedRows'
import DocumentPreview from './DocumentPreview.vue'

const props = defineProps<{ doc: LibraryDocument; canManage: boolean }>()
const { items, total, offset, loading, error, load } = usePagedRows((page, signal) =>
  listChunks(props.doc.knowledge_base_id, props.doc.document_id, page, signal))
const preview = shallowRef<{ assetId?: string; page?: number; title: string }>()
const previewArea = ref<HTMLElement>()
onMounted(() => load(0))

function locate(chunk: Chunk) {
  const lines = chunk.start_line === chunk.end_line ? `第 ${chunk.start_line} 行` : `第 ${chunk.start_line}–${chunk.end_line} 行`
  const table = chunk.chunk_type === 'table' ? '表格 · ' + chunk.row_count + ' 行'
    : chunk.row_index ? '表格第 ' + chunk.row_index + ' 行' : undefined
  return [table, chunk.quality === 'low' ? '需复核' : undefined, chunk.source_path, chunk.page ? `第 ${chunk.page} 页` : undefined, chunk.section,
    chunk.paragraph ? `第 ${chunk.paragraph} 段` : undefined, chunk.start_line ? lines : undefined].filter(Boolean).join(' · ')
}

async function open(chunk?: Chunk, figure = false) {
  preview.value = {
    assetId: figure ? chunk?.asset_id ?? undefined : undefined,
    page: chunk?.page ?? undefined,
    title: figure ? chunk?.figure_title || '图表原图' : isPdf(props.doc.filename) ? 'PDF 原件' : '文本原件',
  }
  await nextTick()
  previewArea.value?.scrollIntoView({ block: 'nearest' })
}

function page(next = offset.value) {
  preview.value = undefined
  void load(next)
}
</script>

<template>
  <section class="document-sources" aria-label="文档切片与原件">
    <div class="section-heading">
      <h3>文档切片 <span class="muted">{{ doc.chunk_count }}</span></h3>
      <button class="action" type="button" @click="open()">{{ isPdf(doc.filename) ? '预览 PDF 原件' : '预览文本原件' }}</button>
    </div>
    <div ref="previewArea">
      <DocumentPreview v-if="preview" :key="JSON.stringify(preview)" :kb-id="doc.knowledge_base_id"
        :document-id="doc.document_id" :filename="doc.filename" v-bind="preview" @close="preview = undefined" />
    </div>
    <p v-if="error" class="form-error" role="alert">{{ error }} <button type="button" class="text-action" @click="page()">重试切片</button></p>
    <p v-else-if="loading" class="empty-row" role="status">正在读取切片…</p>
    <p v-else-if="!items.length" class="empty-row">暂无切片。</p>
    <details v-for="(chunk, index) in items" :key="chunk.chunk_id" class="document-chunk">
      <summary>
        <strong>{{ chunk.figure_title || (chunk.asset_id ? '图表切片' : `切片 ${offset + index + 1}`) }}</strong>
        <span class="muted">{{ locate(chunk) || chunk.chunk_id }}</span>
      </summary>
      <div class="knowledge-actions">
        <button v-if="chunk.page && isPdf(doc.filename)" type="button" class="action" @click="open(chunk)">查看 PDF 第 {{ chunk.page }} 页</button>
        <button v-if="chunk.asset_id" type="button" class="action" @click="open(chunk, true)">查看图表原图</button>
      </div>
      <p v-if="chunk.figure_kind" class="muted">图表类型 {{ chunk.figure_kind }}</p>
      <h4>{{ chunk.asset_id ? '原始图注' : '切片原文' }}</h4>
      <pre class="source-text">{{ chunk.text || '此切片没有原文文字。' }}</pre>
      <template v-if="canManage && chunk.search_text">
        <h4>检索增强文本</h4>
        <p v-if="chunk.asset_id && chunk.search_text.includes('图表模型说明：')" class="muted">图表模型说明由模型生成。</p>
        <pre class="source-text">{{ chunk.search_text }}</pre>
      </template>
    </details>
    <WorkPagination :offset="offset" :total="total" :loading="loading" @page="page" />
  </section>
</template>
