<script setup lang="ts">
import { computed, ref } from 'vue'
import type { ExperimentHit, GraphEdge } from '../../api/experiments'
import type { ExperimentRun } from './useExperiments'
import { channelLabel, hitName, hydeLabel, stageLabel, stageTime, statusLabel } from './experimentText'
import ExperimentRanking from './ExperimentRanking.vue'
import ExperimentRecall from './ExperimentRecall.vue'

const props = defineProps<{ run: ExperimentRun }>()
const emit = defineEmits<{ source: [hit: ExperimentHit]; edge: [edge: GraphEdge] }>()
const copied = ref('')
const sources = computed(() => new Map(Object.values(props.run.result?.lists ?? {})
  .flatMap(list => list.hits).map(hit => [hit.key, hit])))
const intentLabel = { CHAT: '闲聊', KNOWLEDGE: '知识查询', ANALYSIS: '分析查询' }

async function copyTrace() {
  try {
    await navigator.clipboard.writeText(props.run.trace)
    copied.value = '已复制 Trace ID'
  } catch {
    copied.value = '请选中 Trace ID 手动复制'
  }
}
</script>

<template>
  <article class="experiment-result">
    <div class="section-heading">
      <h2>运行结果</h2>
      <span class="muted">请求用时 {{ stageTime(run.elapsedMs) }}</span>
    </div>
    <div v-if="run.trace" class="experiment-trace">
      <span>Trace ID <code>{{ run.trace }}</code></span>
      <button class="text-action" type="button" @click="copyTrace">复制 Trace ID</button>
      <span v-if="copied" role="status">{{ copied }}</span>
    </div>
    <p v-if="run.error" class="form-error" role="alert">{{ run.error }}</p>
    <details class="experiment-list">
      <summary>本次输入</summary>
      <p class="experiment-excerpt">{{ run.input.question }}</p>
      <p>知识库 {{ run.input.kb_ids.join('、') }}</p>
      <p>
        {{ run.input.mode === 'smart' ? '智能' : '快速' }} ·
        {{ run.input.channels.map(channel => channelLabel[channel] ?? 'MCP').join('、') }} ·
        HyDE {{ hydeLabel[run.input.hyde] }} · Rerank {{ run.input.rerank ? '开启' : '关闭' }} · RRF k {{ run.input.rrf_k }}
      </p>
      <p>TopK {{ Object.entries(run.input.top_k).map(([key, n]) => `${channelLabel[key]} ${n}`).join('、') }}</p>
    </details>
    <template v-if="run.result">
      <dl class="experiment-times" aria-label="节点耗时">
        <div v-for="(ms, name) in run.result.node_ms" :key="name">
          <dt>{{ stageLabel[name] ?? name }}</dt><dd>{{ stageTime(ms) }}</dd>
        </div>
      </dl>
      <section class="experiment-section" aria-label="查询计划">
        <div class="section-heading">
          <h3>查询计划</h3><span class="muted">{{ intentLabel[run.result.understanding.intent] }}</span>
        </div>
        <p v-if="run.result.understanding.degraded" class="form-notice">查询理解降级，已保留原问题。</p>
        <p v-if="run.result.understanding.clarify">查询理解提示补充主体、年份或指标。</p>
        <dl class="experiment-plan">
          <dt>理解后问题</dt><dd>{{ run.result.understanding.resolved || '—' }}</dd>
          <dt>独立改写</dt><dd>{{ run.result.understanding.rewrite || '—' }}</dd>
          <dt>实体</dt><dd>{{ run.result.understanding.entities.join('、') || '—' }}</dd>
          <dt>年份</dt><dd>{{ run.result.understanding.years.join('、') || '—' }}</dd>
          <dt>逐项检索</dt><dd>{{ run.result.understanding.subquestions?.join(' / ') || '原问题' }}</dd>
          <dt>查询扩展</dt><dd v-if="run.result.understanding.expansions.length">
            <ul><li v-for="text in run.result.understanding.expansions" :key="text">{{ text }}</li></ul>
          </dd><dd v-else>—</dd>
          <dt>HyDE</dt><dd>{{ statusLabel[run.result.understanding.hyde_status] }}</dd>
        </dl>
        <ol v-if="run.result.coverage?.length" class="experiment-hits">
          <li v-for="part in run.result.coverage" :key="part.question">
            {{ part.question }}
            <p :class="part.selected ? 'muted' : 'form-error'">
              {{ part.candidates }} 条候选 · {{ part.selected }} 条入选 · {{ part.tables }} 张表
              {{ part.selected ? '' : ' · 缺少入选证据' }}
            </p>
          </li>
        </ol>
        <details v-if="run.result.understanding.hyde" class="experiment-list">
          <summary>查看 HyDE 假设文本（仅用于检索）</summary>
          <p class="experiment-excerpt">{{ run.result.understanding.hyde }}</p>
        </details>
      </section>
      <ExperimentRecall :lists="run.result.lists" :sources="sources" @source="emit('source', $event)" @edge="emit('edge', $event)" />
      <ExperimentRanking :rows="run.result.ranking" :sources="sources" :status="run.result.rerank_status" @source="emit('source', $event)" />
      <section class="experiment-section" aria-label="最终证据">
        <h3>最终证据</h3>
        <p v-if="!run.result.context.length" class="empty-row">本次没有可用证据。可展开通道状态查看原因。</p>
        <ol v-else class="experiment-hits">
          <li v-for="passage in run.result.context" :key="passage.keys.join('|')">
            <p class="experiment-excerpt">{{ passage.text }}</p>
            <ul class="experiment-passage-keys">
              <li v-for="key in passage.keys" :key="key">
                <button v-if="sources.has(key)" class="text-action" type="button" @click="emit('source', sources.get(key)!)">
                  {{ hitName(sources.get(key)!) }} · {{ sources.get(key)!.locator?.chunk_id ?? key }}
                </button>
                <code v-else>{{ key }}</code>
              </li>
            </ul>
          </li>
        </ol>
      </section>
    </template>
  </article>
</template>
