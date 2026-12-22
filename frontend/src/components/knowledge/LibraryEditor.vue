<script setup lang="ts">
import { onBeforeUnmount, reactive, ref } from 'vue'
import { saveLibrary } from '../../api/knowledge'
import type { Library } from '../../api/libraryAccess'
import { failure } from '../../views/accountText'

const props = defineProps<{ library?: Library }>()
const emit = defineEmits<{ saved: [id: string]; close: [] }>()
const draft = reactive({
  name: props.library?.name || props.library?.id || '',
  description: props.library?.description ?? '',
  graph_enabled: props.library?.graph_enabled ?? false,
})
const lifetime = new AbortController()
const saving = ref(false)
const error = ref('')
onBeforeUnmount(() => lifetime.abort())

async function save() {
  if (saving.value || !draft.name.trim()) return
  error.value = ''
  saving.value = true
  try {
    const library = await saveLibrary({ ...draft, name: draft.name.trim() }, lifetime.signal, props.library?.id)
    if (library) emit('saved', library.id)
  } catch (cause) {
    if (!lifetime.signal.aborted) error.value = failure(cause)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <form class="form-stack knowledge-form" @submit.prevent="save">
    <h3>{{ library ? '编辑知识库' : '新建知识库' }}</h3>
    <fieldset class="form-stack" :disabled="saving">
      <label>名称<input v-model="draft.name" required maxlength="128" /></label>
      <label>描述<textarea v-model="draft.description" rows="3" maxlength="2000" /></label>
      <label class="inline-check"><input v-model="draft.graph_enabled" type="checkbox" />启用图谱</label>
      <p v-if="library && !!library.graph_enabled !== draft.graph_enabled" class="muted">
        {{ draft.graph_enabled ? '启用后可为后续上传选择图谱抽取范围。' : '关闭后立即停止该库的图谱检索。' }}
      </p>
    </fieldset>
    <p v-if="error" class="form-error" role="alert">{{ error }}</p>
    <div class="knowledge-actions">
      <button type="submit" class="action primary" :disabled="saving || !draft.name.trim()">{{ saving ? '正在保存…' : '保存知识库' }}</button>
      <button type="button" class="action" :disabled="saving" @click="$emit('close')">取消</button>
    </div>
  </form>
</template>
