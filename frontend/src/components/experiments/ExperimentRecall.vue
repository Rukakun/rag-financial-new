<script setup lang="ts">
import type { ExperimentHit, GraphEdge, RecallList } from '../../api/experiments'
import { channelLabel, hitName, recallReason, scoreText, stageTime, statusLabel } from './experimentText'

defineProps<{ lists: Record<string, RecallList>; sources: Map<string, ExperimentHit> }>()
const emit = defineEmits<{ source: [hit: ExperimentHit]; edge: [edge: GraphEdge] }>()
</script>

<template>
  <section class="experiment-section" aria-label="通道召回">
    <h3>通道召回</h3>
    <details v-for="(list, name) in lists" :key="name" class="experiment-list">
      <summary>
        <span>{{ channelLabel[name] ?? name }}</span>
        <span :data-status="list.status" class="experiment-status">{{ statusLabel[list.status] }}</span>
        <span class="muted">{{ list.hits.length }} 条 · {{ stageTime(list.elapsed_ms) }}</span>
      </summary>
      <p v-if="list.reason" class="muted">{{ recallReason(list.reason, list.status) }}</p>
      <ol v-if="list.hits.length" class="experiment-hits">
        <li v-for="hit in list.hits" :key="hit.key" :value="hit.rank">
          <div class="section-heading">
            <button type="button" class="text-action" @click="emit('source', hit)">{{ hitName(hit) }}</button>
            <span class="muted">原始分 {{ scoreText(hit.score) }}</span>
          </div>
          <p v-if="hit.locator?.chunk_type === 'table'" class="muted">
            表格 · {{ hit.locator.row_count }} 行 {{ hit.locator.quality === 'low' ? '· 质量待核对' : '' }}
          </p>
          <p v-if="hit.locator?.source_path" class="muted">{{ hit.locator.source_path }}</p>
          <p class="experiment-excerpt">{{ hit.text }}</p>
          <ol v-if="hit.path.length" class="graph-edges" aria-label="关系路径">
            <li v-for="(edge, index) in hit.path" :key="index">
              <strong>{{ edge.subject }} → {{ edge.predicate }} → {{ edge.object_name }}</strong>
              <blockquote>{{ edge.quote }}</blockquote>
              <button v-if="sources.has(edge.key)" type="button" class="text-action"
                @click="emit('source', sources.get(edge.key)!)">查看此边来源</button>
              <button v-else type="button" class="text-action" @click="emit('edge', edge)">查看此边来源</button>
            </li>
          </ol>
        </li>
      </ol>
    </details>
  </section>
</template>
