<script setup lang="ts">
import { computed } from 'vue'
import type { ExperimentHit, RankedHit } from '../../api/experiments'
import { channelLabel, hitName, scoreText, statusLabel } from './experimentText'

const props = defineProps<{ rows: RankedHit[]; sources: Map<string, ExperimentHit>; status: string }>()
const emit = defineEmits<{ source: [hit: ExperimentHit] }>()
const entries = computed(() => props.rows.map(row => ({ row, hit: props.sources.get(row.key) })))
</script>

<template>
  <section class="experiment-section" aria-label="融合与重排">
    <div class="section-heading">
      <h3>融合与重排名次</h3>
      <span :data-status="status" class="experiment-status">重排{{ statusLabel[status] }}</span>
    </div>
    <p v-if="status === 'failed'" class="muted">重排服务异常，本次按融合名次取证。</p>
    <p v-if="!rows.length" class="empty-row">没有候选可参与排序。</p>
    <div v-else class="table-scroll" tabindex="0" aria-label="融合和重排名次，可横向滚动">
      <table class="work-table experiment-rank">
        <thead><tr><th scope="col">候选出处</th><th scope="col">融合名次</th><th scope="col">重排名次</th>
          <th scope="col">名次变化</th><th scope="col">融合分与通道贡献</th><th scope="col">重排分</th></tr></thead>
        <tbody>
          <tr v-for="{ row, hit } in entries" :key="row.key">
            <td><button v-if="hit" type="button" class="text-action" @click="emit('source', hit)">{{ hitName(hit) }}</button>
              <code>{{ hit?.locator?.chunk_id ?? row.key }}</code></td>
            <td>{{ row.fused_rank }}</td>
            <td>{{ row.rerank_rank ?? '—' }}</td>
            <td>{{ row.rerank_rank === null ? '—' : row.rerank_rank === row.fused_rank ? '持平'
              : `${row.rerank_rank < row.fused_rank ? '上升' : '下降'} ${Math.abs(row.fused_rank - row.rerank_rank)}` }}</td>
            <td><details><summary>{{ scoreText(row.fused_score) }}</summary>
              <ul><li v-for="(score, channel) in row.contributions" :key="channel">{{ channelLabel[channel] ?? channel }} {{ scoreText(score) }}</li></ul>
            </details></td>
            <td>{{ scoreText(row.rerank_score) }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </section>
</template>
