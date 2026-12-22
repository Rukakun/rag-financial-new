<script setup lang="ts">
import type { Conversation } from '../../api/conversations'
import { PAGE_SIZE } from '../../api/admin'
import WorkPagination from '../WorkPagination.vue'

defineProps<{
  items: Conversation[]; active?: string; offset: number; total: number
  loading: boolean; busy: boolean; error: string
}>()
const emit = defineEmits<{ open: [conversation?: Conversation]; remove: [conversation: Conversation]; page: [offset: number] }>()
</script>

<template>
  <section class="chat-history" aria-label="会话记录">
    <div class="section-heading">
      <h2>会话记录</h2>
      <button type="button" class="action" :disabled="busy" @click="emit('open')">新建会话</button>
    </div>
    <p v-if="error" class="form-error" role="alert">{{ error }}</p>
    <p v-else-if="loading" role="status">正在读取会话…</p>
    <p v-else-if="!items.length" class="empty-row">暂无会话</p>
    <ul v-else>
      <li v-for="item in items" :key="item.id" :class="{ 'active-session': item.id === active }">
        <button type="button" :disabled="busy" :aria-current="item.id === active ? 'true' : undefined"
          class="session-title" @click="emit('open', item)">
          <span>{{ item.title }}</span>
          <time :datetime="item.updated_at">{{ new Date(item.updated_at).toLocaleDateString() }}</time>
        </button>
        <button type="button" class="text-action" :disabled="busy" :aria-label="`删除会话 ${item.title}`"
          @click="emit('remove', item)">删除</button>
      </li>
    </ul>
    <WorkPagination v-if="total > PAGE_SIZE" :offset="offset" :total="total" :loading="loading || busy" @page="emit('page', $event)" />
  </section>
</template>
