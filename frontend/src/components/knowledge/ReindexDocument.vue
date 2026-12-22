<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue'
import { reindex } from '../../api/knowledge'
import type { LibraryDocument } from '../../api/libraryAccess'
import { failure } from '../../views/accountText'

const props = defineProps<{ doc: LibraryDocument }>()
const emit = defineEmits<{ queued: [id: string] }>()
const values = ref({
  company: props.doc.company, year: props.doc.year, document_type: props.doc.document_type,
  ticker: props.doc.ticker ?? '', aliases: props.doc.aliases?.join('、') ?? '',
})
const sending = ref(false)
const error = ref('')
const controller = new AbortController()
onBeforeUnmount(() => controller.abort())

async function submit() {
  if (sending.value) return
  sending.value = true
  error.value = ''
  try {
    const task = await reindex(props.doc, {
      ...values.value, year: values.value.year || null,
      aliases: values.value.aliases.split(/[,，、]/).map(x => x.trim()).filter(Boolean),
    }, controller.signal)
    if (task) emit('queued', task.task_id)
  } catch (e) {
    if (!controller.signal.aborted) error.value = failure(e)
  } finally {
    sending.value = false
  }
}
</script>

<template>
  <details class="document-chunk">
    <summary>校正资料信息与重建索引</summary>
    <form class="form-stack" @submit.prevent="submit">
      <p class="muted">留空的字段将重新识别。核验通过后切换版本，期间可继续检索原版本。</p>
      <fieldset class="form-grid" :disabled="sending">
        <label>报告主体<input v-model="values.company" maxlength="128" /></label>
        <label>证券代码<input v-model="values.ticker" maxlength="32" /></label>
        <label>报告年度<input v-model.number="values.year" type="number" min="1900" max="2100" /></label>
        <label>文档类型<input v-model="values.document_type" maxlength="128" /></label>
        <label>别名（逗号分隔）<input v-model="values.aliases" /></label>
      </fieldset>
      <p v-if="error" class="form-error" role="alert">{{ error }}</p>
      <button class="action primary" :disabled="sending">保存并重建三路索引</button>
    </form>
  </details>
</template>
