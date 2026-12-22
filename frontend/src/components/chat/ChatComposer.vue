<script setup lang="ts">
import { ref } from 'vue'
import type { Ask } from '../../types/api'

const props = defineProps<{ busy: boolean; running: boolean; kbIds: readonly string[]; loading: boolean }>()
const emit = defineEmits<{ send: [body: Ask, accepted: () => void]; stop: [] }>()
const question = ref('')
const mode = ref<NonNullable<Ask['mode']>>('smart')
const web = ref(false)

function send() {
  const text = question.value.trim()
  if (props.busy || props.loading || !props.kbIds.length || !text) return
  emit('send', { question: text, kb_ids: [...props.kbIds], mode: mode.value, web: web.value },
    () => { question.value = '' })
}

function enter(event: KeyboardEvent) {
  if (event.isComposing || event.keyCode === 229 || event.shiftKey || event.repeat) return
  event.preventDefault()
  send()
}
</script>

<template>
  <form class="chat-composer form-stack" @submit.prevent="send">
    <label>问题
      <textarea v-model="question" maxlength="3000" rows="3" :disabled="busy"
        placeholder="输入问题，或追问报告期、主体和指标" @keydown.enter="enter"></textarea>
    </label>
    <div class="toolbar">
      <div class="chat-options">
        <label>模式
          <select v-model="mode" :disabled="busy"><option value="smart">智能</option><option value="fast">快速</option></select>
        </label>
        <label><input v-model="web" type="checkbox" :disabled="busy">允许本轮联网</label>
      </div>
      <button v-if="running" type="button" class="action danger" @click="emit('stop')">停止生成</button>
      <button v-else type="submit" class="action primary" :disabled="busy || loading || !kbIds.length || !question.trim()">发送</button>
    </div>
  </form>
</template>
