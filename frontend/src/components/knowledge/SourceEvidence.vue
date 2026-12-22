<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { isPdf, readChunk } from '../../api/knowledge'
import type { Citation } from '../../api/conversations'
import { failure } from '../../views/accountText'
import DocumentPreview from './DocumentPreview.vue'
import { sourceUrl } from './sourceUrl'

const props = defineProps<{ source: Citation; kbId?: string; numbered?: boolean }>()
const emit = defineEmits<{ close: [] }>()
const locator = computed(() => props.source.locator)
const library = computed(() => locator.value?.knowledge_base_id ?? props.kbId)
const link = computed(() => sourceUrl(props.source.url))
const state = new AbortController()
const excerpt = ref('')
const error = ref('')
const loading = ref(false)
const preview = ref(!!locator.value?.asset_id || !!(locator.value?.page && isPdf(locator.value.filename)))

async function load() {
  if (!props.source.available || !locator.value || !library.value || preview.value) return
  loading.value = true
  try {
    const item = await readChunk(library.value, locator.value.document_id, locator.value.chunk_id, state.signal)
    state.signal.throwIfAborted()
    if (!item) {
      error.value = '来源切片已失效。'
      return
    }
    excerpt.value = item.text
  } catch (cause) {
    if (!state.signal.aborted) error.value = failure(cause)
  } finally { loading.value = false }
}

onMounted(load)
onBeforeUnmount(() => state.abort())
</script>

<template>
  <section class="source-evidence" aria-label="引用详情">
    <div class="section-heading">
      <h3><span v-if="numbered !== false">[{{ source.n }}] </span>{{ source.title }}</h3>
      <button class="text-action" type="button" @click="emit('close')">关闭来源</button>
    </div>
    <p v-if="!source.available" class="form-error">此来源已失效。</p>
    <template v-else-if="source.kind === 'web'">
      <p class="muted">网络来源<span v-if="link"> · {{ link.hostname }}</span></p>
      <p v-if="source.published_at">发布日期 {{ source.published_at }}</p>
      <a v-if="link" :href="link.href" target="_blank" rel="noopener noreferrer">打开网页</a>
      <p v-else>网页链接不可用。</p>
    </template>
    <template v-else-if="locator && library">
      <p class="muted">
        本地{{ locator.asset_id ? '图表' : '文档' }}
        <span v-if="locator.page"> · 第 {{ locator.page }} 页</span>
        <span v-if="locator.section"> · {{ locator.section }}</span>
        <span> · 第 {{ locator.paragraph }} 段</span>
      </p>
      <DocumentPreview v-if="preview"
        :kb-id="library" :document-id="locator.document_id" :filename="locator.filename"
        :asset-id="locator.asset_id ?? undefined" :page="locator.page ?? undefined"
        :title="locator.asset_id ? '原图' : '原件'" @close="emit('close')" />
      <p v-else-if="loading" role="status">正在读取来源…</p>
      <p v-else-if="error" class="form-error" role="alert">{{ error }}</p>
      <template v-else-if="excerpt">
        <pre class="source-text">{{ excerpt }}</pre>
        <button type="button" class="action" @click="preview = true">
          {{ isPdf(locator.filename) ? '从第一页打开 PDF' : '查看完整原件' }}
        </button>
      </template>
    </template>
    <p v-else>来源位置不可用，请刷新历史。</p>
  </section>
</template>
