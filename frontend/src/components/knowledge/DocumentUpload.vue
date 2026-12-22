<script setup lang="ts">
import { computed, onBeforeUnmount, reactive, ref, shallowRef } from 'vue'
import { isPdf, uploadDocument, type UploadOptions, type UploadResult } from '../../api/knowledge'
import { failure } from '../../views/accountText'

const props = defineProps<{ kbId: string; graphEnabled: boolean }>()
const emit = defineEmits<{ uploaded: []; open: [id: string] }>()
const files = shallowRef<File[]>([])
const input = ref<HTMLInputElement>()
const options = reactive<UploadOptions>({
  parser: 'auto', company: '', year: '', document_type: '',
  graph_scope: 'off', graph_sections: '', graph_pages: '',
})
const allPdf = computed(() => files.value.length > 0 && files.value.every(file => isPdf(file.name)))
const includesPdf = computed(() => files.value.some(file => isPdf(file.name)))
const results = reactive<{ name: string; result?: UploadResult; error?: string }[]>([])
const lifetime = new AbortController()
const uploading = ref(false)
onBeforeUnmount(() => lifetime.abort())

function select(event: Event) {
  files.value = Array.from((event.target as HTMLInputElement).files ?? [])
  if (!includesPdf.value) options.parser = 'auto'
  if (!allPdf.value && options.graph_scope === 'pages') options.graph_scope = 'off'
}

async function upload() {
  if (uploading.value || !files.value.length) return
  uploading.value = true
  results.length = 0
  const config = { ...options, graph_scope: props.graphEnabled ? options.graph_scope : 'off' } as const
  for (const file of files.value) {
    if (lifetime.signal.aborted) break
    try {
      const result = await uploadDocument(props.kbId, file, config, lifetime.signal)
      if (result) results.push({ name: file.name, result })
    } catch (cause) {
      if (!lifetime.signal.aborted) results.push({ name: file.name, error: failure(cause) })
    }
  }
  uploading.value = false
  files.value = []
  if (input.value) input.value.value = ''
  if (!lifetime.signal.aborted && results.some(row => row.result)) emit('uploaded')
}
</script>

<template>
  <details class="knowledge-upload">
    <summary>上传文档</summary>
    <form class="form-stack" @submit.prevent="upload">
      <fieldset class="form-stack" :disabled="uploading">
        <label>选择文件
          <input ref="input" type="file" accept=".pdf,.md,.markdown,.txt,.json,.jsonl" multiple required @change="select" />
        </label>
        <p class="muted">支持 PDF、Markdown、TXT、JSON 和 JSONL。每份文件单独识别主体、报告年度与类型，不确定的字段留空。</p>
        <details>
          <summary>高级设置与手工覆盖</summary>
          <p class="muted">下方填写的值将用于本批全部文件。报告年度按披露期间填写。导入问答对需显式填写 FAQ。</p>
        <div class="form-grid">
          <label>PDF 解析器
            <select v-model="options.parser" :disabled="!includesPdf">
              <option value="auto">自动</option><option value="pymupdf">PyMuPDF</option>
              <option value="mineru">MinerU 离线</option><option value="mineru_api">MinerU API</option>
            </select>
          </label>
          <label>报告主体<input placeholder="如 平安银行" v-model="options.company" maxlength="128" /></label>
          <label>报告年度<input v-model="options.year" type="number" min="1900" max="2100" placeholder="如 2024" /></label>
          <label>文档类型<input placeholder="如 年报、研报或政策" v-model="options.document_type" maxlength="128" /></label>
          <label v-if="graphEnabled">图谱抽取范围
            <select v-model="options.graph_scope">
              <option value="off">不抽取</option><option value="document">全文</option>
              <option value="sections">按章节</option><option v-if="allPdf" value="pages">按 PDF 页码</option>
            </select>
          </label>
        </div>
        <label v-if="graphEnabled && options.graph_scope === 'sections'">完整章节路径，每行一条
          <textarea v-model="options.graph_sections" rows="3" required maxlength="4096" />
        </label>
        <label v-if="graphEnabled && options.graph_scope === 'pages'">PDF 物理页码，如 2,4-6
          <input v-model="options.graph_pages" required maxlength="1024" />
        </label>
        </details>
      </fieldset>
      <button type="submit" class="action primary" :disabled="uploading || !files.length">
        {{ uploading ? `正在提交（${results.length}/${files.length}）…` : '提交文件' }}
      </button>
    </form>
    <ul v-if="results.length" class="upload-results" aria-live="polite">
      <li v-for="(row, index) in results" :key="index">
        <strong>{{ row.name }}</strong>
        <span v-if="row.error" class="form-error">{{ row.error }}</span>
        <template v-if="row.result">
          <span>{{ row.result.duplicate ? '重复文件，沿用原任务' : '已接收，等待加工' }}</span>
          <button class="text-action" type="button" @click="$emit('open', row.result.document_id)">查看详情</button>
        </template>
      </li>
    </ul>
  </details>
</template>
