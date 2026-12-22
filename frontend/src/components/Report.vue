<script setup lang="ts">
import type { Sample } from './samples'
import { samples } from './samples'
defineProps<{ item: Sample }>()
</script>

<template>
  <article class="paper">
    <div class="running">澄川银行股份有限公司 <span>2024 年年度报告</span></div>
    <h3>第三节　管理层讨论与分析</h3>
    <h4>经营业绩概览</h4>
    <p>报告期内，本行持续优化资产负债结构，经营业绩稳步提升。全年实现<mark>{{ item.note }}
      {{ item.value }} 亿元，同比增长 {{ item.growth }}%。</mark></p>
    <table>
      <caption>单位：人民币亿元</caption>
      <thead><tr><th>主要指标</th><th>2024 年</th><th>2023 年</th></tr></thead>
      <tbody>
        <tr v-for="row in samples" :key="row.name" :class="{ cited: row.name === item.name }">
          <td>{{ row.name }}</td><td>{{ row.value }}</td><td>{{ row.last }}</td>
        </tr>
      </tbody>
    </table>
    <footer>{{ item.page }}</footer>
  </article>
</template>
