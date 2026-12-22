<script setup lang="ts">
import { computed } from 'vue'
import { hydeLabel, stageTime } from './experimentText'
import type { ExperimentRun } from './useExperiments'

const props = defineProps<{ runs: ExperimentRun[]; selected: number }>()
const emit = defineEmits<{ change: [index: number] }>()
const comparison = computed(() => {
  const [first, second] = props.runs
  if (!first?.result || !second?.result) return
  const left = new Set(first.result.context.flatMap(item => item.keys))
  const right = new Set(second.result.context.flatMap(item => item.keys))
  const shared = [...left].filter(key => right.has(key)).length
  return { shared, left: left.size - shared, right: right.size - shared }
})
</script>

<template>
  <section class="experiment-comparison" aria-labelledby="compare-title">
    <h2 id="compare-title">HyDE 对比</h2>
    <div class="experiment-compare-grid">
      <button v-for="(run, index) in runs" :key="run.input.hyde" class="experiment-compare-option"
        type="button" :aria-pressed="selected === index" @click="emit('change', index)">
        <strong>HyDE {{ hydeLabel[run.input.hyde] }}</strong>
        <span>{{ run.error ? '运行失败' : `融合候选 ${run.result?.ranking.length ?? 0} 条` }}</span>
        <span>{{ stageTime(run.elapsedMs) }}</span>
        <code v-if="run.trace">{{ run.trace }}</code>
      </button>
    </div>
    <p v-if="comparison" class="muted">最终来源共同 {{ comparison.shared }} 条，关闭时独有 {{ comparison.left }} 条，开启时独有 {{ comparison.right }} 条。</p>
  </section>
</template>
