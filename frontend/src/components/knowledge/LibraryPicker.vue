<script setup lang="ts">
import type { Library } from '../../api/libraryAccess'

const props = defineProps<{ libraries: Library[]; selected: readonly string[]; disabled?: boolean }>()
const emit = defineEmits<{ change: [ids: string[]] }>()
function toggle(id: string, event: Event) {
  const checked = (event.target as HTMLInputElement).checked
  emit('change', checked ? [...props.selected, id] : props.selected.filter(item => item !== id))
}
</script>

<template>
  <fieldset class="library-picker" :disabled="disabled">
    <legend>知识库</legend>
    <div v-if="libraries.length" class="check-list">
      <label v-for="library in libraries" :key="library.id">
        <input type="checkbox" :checked="selected.includes(library.id)"
          :disabled="selected.length >= 20 && !selected.includes(library.id)" @change="toggle(library.id, $event)">
        {{ library.name || library.id }}
      </label>
    </div>
    <p v-else class="muted">当前没有可用知识库。</p>
  </fieldset>
</template>
