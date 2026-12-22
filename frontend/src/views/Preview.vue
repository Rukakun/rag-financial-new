<script setup lang="ts">
import { computed, onUnmounted, ref } from 'vue'
import { ElButton, ElDrawer } from 'element-plus'
import 'element-plus/es/components/drawer/style/css'
import 'element-plus/es/components/overlay/style/css'
import 'element-plus/es/components/icon/style/css'
import { Fold, Expand, Document, ChatLineRound, Close, VideoPlay, VideoPause } from '@element-plus/icons-vue'
import { samples, type Sample } from '../components/samples'
import Report from '../components/Report.vue'
import { replay } from '../components/replay'
import '../styles/preview.css'

const item = ref(samples[0])
const left = ref(true)
const right = ref(true)
const drawer = ref<'history' | 'source'>()
const running = ref(false)
const stopped = ref(false)
const text = ref('')
const ready = computed(() => !running.value && !stopped.value)
let active: AbortController | undefined

function panel(side: 'history' | 'source', open = true) {
  if (matchMedia('(max-width: 1000px)').matches) drawer.value = side
  else if (side === 'history') left.value = open
  else right.value = open
}
function choose(row: Sample) {
  active?.abort()
  active = undefined
  running.value = stopped.value = false
  item.value = row
  drawer.value = undefined
}
async function play() {
  if (running.value) return active?.abort()
  active = new AbortController()
  const request = active
  running.value = true
  stopped.value = false
  text.value = ''
  try {
    await replay(item.value, request.signal, delta => { text.value += delta })
  } catch {
    if (request === active) stopped.value = true
  } finally {
    if (request === active) running.value = false
  }
}
onUnmounted(() => active?.abort())
</script>

<template>
  <main class="workspace">
    <aside v-if="left" class="history">
      <div class="bar">示例会话
        <button aria-label="收起会话" @click="panel('history', false)"><Fold /></button>
      </div>
      <div class="topics">
        <button v-for="row in samples" :key="row.name" :aria-pressed="row.name === item.name"
          @click="choose(row)"><ChatLineRound />{{ row.name }}</button>
      </div>
    </aside>
    <section class="answer">
      <div class="bar">
        <button :class="{ compact: left }" aria-label="展开会话" @click="panel('history')"><Expand /></button>
        <Document />澄川银行年报 <span class="demo">模拟数据</span>
        <button :class="{ compact: right }" @click="panel('source')">查看原文</button>
      </div>
      <div class="reading">
        <h1>{{ item.question }}</h1>
        <div class="byline"><i></i>年报解读</div>
        <p aria-live="polite">
          <template v-if="ready">2024 年，澄川银行实现{{ item.note }}
            <strong>{{ item.value }} 亿元</strong>，同比增长 {{ item.growth }}%。
            <button class="cite" aria-label="查看引用 1" @click="panel('source')">[1]</button>
          </template>
          <template v-else>{{ text }} {{ stopped ? '（已停止，回答未完成）' : '…' }}</template>
        </p>
        <figure v-if="ready">
          <figcaption>{{ item.name }}对比 <span>单位：亿元</span></figcaption>
          <div v-for="(value, index) in [item.last, item.value]" :key="index" class="row">
            {{ 2023 + index }} 年
            <div><i :style="{ width: Number(value) / Number(item.value) * 100 + '%' }"></i></div>
            <b>{{ value }}</b>
          </div>
        </figure>
        <button v-if="ready" class="source" @click="panel('source')">
          <Document />澄川银行 2024 年年度报告<span>第 {{ item.page }} 页</span>
        </button>
        <div class="controls">
          <ElButton type="primary" :icon="running ? VideoPause : VideoPlay" @click="play">
            {{ running ? '停止生成' : '重播回答' }}
          </ElButton>
          <span>仅供演示，未连接真实资料</span>
        </div>
      </div>
    </section>
    <aside v-if="right" class="evidence">
      <div class="bar">引用原文 <span>第 {{ item.page }} 页</span>
        <button aria-label="收起原文" @click="panel('source', false)"><Close /></button>
      </div>
      <Report :item="item" />
    </aside>
    <ElDrawer :model-value="!!drawer" :direction="drawer === 'history' ? 'ltr' : 'rtl'"
      :title="drawer === 'history' ? '示例会话' : '引用原文'" size="min(440px, 100%)"
      @close="drawer = undefined">
      <div v-if="drawer === 'history'" class="topics">
        <button v-for="row in samples" :key="row.name" :aria-pressed="row.name === item.name"
          @click="choose(row)"><ChatLineRound />{{ row.name }}</button>
      </div>
      <Report v-else :item="item" />
    </ElDrawer>
  </main>
</template>
