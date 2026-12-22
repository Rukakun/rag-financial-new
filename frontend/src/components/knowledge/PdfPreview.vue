<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { readPdfPage } from '../../api/knowledge'
import { failure } from '../../views/accountText'

const props = defineProps<{ kbId: string; documentId: string; page?: number }>()
const active = new AbortController()
const pageNumber = ref(props.page ?? 1)
const pages = ref(0)
const url = ref('')
const loading = ref(false)
const error = ref('')

function releasePage() {
  if (url.value) URL.revokeObjectURL(url.value)
  url.value = ''
}

async function load(number = pageNumber.value) {
  if (loading.value) return
  releasePage()
  pageNumber.value = number
  loading.value = true
  error.value = ''
  try {
    const result = await readPdfPage(props.kbId, props.documentId, number, active.signal)
    url.value = URL.createObjectURL(result.data)
    pages.value = result.pages
  } catch (cause) {
    if (!active.signal.aborted) error.value = failure(cause)
  } finally {
    loading.value = false
  }
}

onMounted(() => load())
onBeforeUnmount(() => {
  active.abort()
  releasePage()
})
</script>

<template>
  <div class="pdf-preview">
    <nav class="pagination" aria-label="PDF 翻页">
      <span aria-live="polite">第 {{ pageNumber }} 页<span v-if="pages"> / 共 {{ pages }} 页</span></span>
      <button class="action" type="button" :disabled="loading || pageNumber <= 1" @click="load(pageNumber - 1)">上一 PDF 页</button>
      <button class="action" type="button" :disabled="loading || pageNumber >= pages" @click="load(pageNumber + 1)">下一 PDF 页</button>
    </nav>
    <p v-if="loading" class="empty-row" role="status">正在读取 PDF 页面…</p>
    <p v-else-if="error" class="form-error" role="alert">{{ error }}
      <button class="text-action" type="button" @click="load()">重试 PDF 页面</button>
      <button v-if="pageNumber > 1" class="text-action" type="button" @click="load(1)">查看第一页</button>
    </p>
    <img v-else-if="url" :src="url" :alt="`PDF 第 ${pageNumber} 页`" />
  </div>
</template>
