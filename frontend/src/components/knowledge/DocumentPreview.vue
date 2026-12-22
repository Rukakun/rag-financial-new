<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { isPdf, readFigure, readOriginal } from '../../api/knowledge'
import { failure } from '../../views/accountText'
import PdfPreview from './PdfPreview.vue'

const props = defineProps<{ kbId: string; documentId: string; filename: string; assetId?: string; page?: number; title: string }>()
defineEmits<{ close: [] }>()
const pdf = computed(() => !props.assetId && isPdf(props.filename))
const lifetime = new AbortController()
const url = ref('')
const pdfDownload = ref('')
const text = ref('')
const loading = ref(false)
const error = ref('')
const downloading = ref(false)
const downloadError = ref('')

async function load() {
  if (loading.value) return
  const signal = lifetime.signal
  loading.value = true
  error.value = ''
  try {
    const file = props.assetId
      ? await readFigure(props.kbId, props.documentId, props.assetId, signal)
      : await readOriginal(props.kbId, props.documentId, false, signal)
    if (!props.assetId) text.value = await file.text()
    signal.throwIfAborted()
    url.value = URL.createObjectURL(file)
  } catch (cause) {
    if (!signal.aborted) error.value = failure(cause)
  } finally {
    loading.value = false
  }
}

async function downloadPdf() {
  if (downloading.value) return
  downloading.value = true
  downloadError.value = ''
  try {
    const file = await readOriginal(props.kbId, props.documentId, true, lifetime.signal)
    if (pdfDownload.value) URL.revokeObjectURL(pdfDownload.value)
    pdfDownload.value = URL.createObjectURL(file)
    const link = document.createElement('a')
    link.href = pdfDownload.value
    link.download = props.filename
    link.click()
  } catch (cause) {
    if (!lifetime.signal.aborted) downloadError.value = failure(cause)
  } finally {
    downloading.value = false
  }
}

onMounted(() => { if (!pdf.value) void load() })
onBeforeUnmount(() => {
  lifetime.abort()
  if (url.value) URL.revokeObjectURL(url.value)
  if (pdfDownload.value) URL.revokeObjectURL(pdfDownload.value)
})
</script>

<template>
  <section class="document-preview" aria-label="来源预览">
    <div class="section-heading">
      <h3>{{ title }}</h3>
      <div class="knowledge-actions">
        <button v-if="pdf" class="action" type="button" :disabled="downloading" @click="downloadPdf">{{ downloading ? '正在获取 PDF…' : '下载原件' }}</button>
        <a v-else-if="url" class="action" :href="url" :download="assetId ? `${assetId}.png` : filename">下载{{ assetId ? '原图' : '原件' }}</a>
        <button class="action" type="button" @click="$emit('close')">关闭预览</button>
      </div>
    </div>
    <p v-if="downloadError" class="form-error" role="alert">{{ downloadError }}</p>
    <PdfPreview v-if="pdf" :kb-id="kbId" :document-id="documentId" :page="page" />
    <p v-else-if="loading" class="empty-row" role="status">正在读取预览…</p>
    <p v-else-if="error" class="form-error" role="alert">{{ error }} <button type="button" class="text-action" @click="load">重试预览</button></p>
    <template v-else-if="url">
      <img v-if="assetId" :src="url" :alt="title" />
      <pre v-else class="source-text">{{ text }}</pre>
    </template>
  </section>
</template>
