<script setup lang="ts">
import { PAGE_SIZE } from '../api/admin'

defineProps<{ offset: number; total: number; loading: boolean }>()
defineEmits<{ page: [offset: number] }>()
</script>

<template>
  <div v-if="total > 0" class="pagination" aria-label="分页">
    <span>{{ offset + 1 }}–{{ Math.min(offset + PAGE_SIZE, total) }} / {{ total }}</span>
    <button type="button" class="action" :disabled="loading || offset === 0" @click="$emit('page', offset - PAGE_SIZE)">上一页</button>
    <button type="button" class="action" :disabled="loading || offset + PAGE_SIZE >= total" @click="$emit('page', offset + PAGE_SIZE)">下一页</button>
  </div>
</template>
