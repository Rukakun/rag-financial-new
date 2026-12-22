<script setup lang="ts">
import { computed } from 'vue'
import type { Citation } from '../../api/conversations'
import type { LiveTurn } from './useChatStream'
import { renderAnswer } from './answerMarkdown'

const props = defineProps<{
  question: string; answer: string; status: LiveTurn['status']; citations: Citation[]
  trace: string; live?: LiveTurn; kind?: string | null
}>()
const emit = defineEmits<{ source: [citation: Citation] }>()
const html = computed(() => renderAnswer(props.answer, props.citations.map(item => item.n)))
const statusText = computed(() => ({
  STREAMING: props.answer ? '正在接收正文' : '正在处理，等待正文',
  CONFIRMING: '正在从历史确认终态',
  UNKNOWN: '终态待确认，请刷新历史',
  FAILED: '生成失败 · 未完成',
  STOPPED: '已停止 · 未完成',
  COMPLETED: ({ PARTIAL: '部分有据', CLARIFY: '需要澄清', REFUSAL: '证据不足' } as Record<string, string>)[props.kind ?? ''] ?? '已完成',
}[props.status]))

function follow(event: MouseEvent) {
  const element = event.target
  if (!(element instanceof HTMLButtonElement)) return
  const citation = props.citations.find(item => item.n === Number(element.dataset.citation))
  if (citation) emit('source', citation)
}
</script>

<template>
  <article class="chat-turn">
    <h2>{{ question }}</h2>
    <p class="chat-status" role="status">{{ statusText }}</p>
    <details v-if="live?.stages.length" class="chat-progress">
      <summary>处理进度</summary>
      <ol><li v-for="(stage, i) in live.stages" :key="i">{{ stage.message }}</li></ol>
    </details>
    <p v-if="live?.error" class="form-error" role="alert">{{ live.error }}</p>
    <div v-if="answer" class="answer-markdown" v-html="html" @click="follow"></div>
    <ul v-if="citations.length" class="answer-sources" aria-label="回答来源">
      <li v-for="item in citations" :key="item.n">
        <button type="button" class="text-action" @click="emit('source', item)">
          [{{ item.n }}] {{ item.title }}<span v-if="!item.available">（已失效）</span>
        </button>
      </li>
    </ul>
    <details v-if="trace" class="chat-progress">
      <summary>请求详情</summary>
      <p>Trace ID <code>{{ trace }}</code></p>
      <p v-if="live?.usage">
        总耗时 {{ live.usage.elapsed_ms }} ms · 首段正文 {{ live.usage.ttft_ms ?? '—' }} ms<br>
        输入 Token {{ live.usage.input_tokens ?? '—' }} · 输出 Token {{ live.usage.output_tokens ?? '—' }}
      </p>
    </details>
  </article>
</template>
