<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import ExperimentCompare from '../components/experiments/ExperimentCompare.vue'
import ExperimentDetails from '../components/experiments/ExperimentDetails.vue'
import ExperimentForm from '../components/experiments/ExperimentForm.vue'
import ExperimentSourceDialog from '../components/experiments/ExperimentSourceDialog.vue'
import { useExperiments } from '../components/experiments/useExperiments'
import '../styles/experiments.css'

const { session, options, libraries, selected, runs, loading, running, error, step, select, run } = useExperiments()
const router = useRouter()
const tab = ref(0)
const result = computed(() => runs.value[tab.value])
const dialog = ref<InstanceType<typeof ExperimentSourceDialog>>()

function closeSource() {
  dialog.value?.close()
}

watch(runs, value => { if (!value.length) { tab.value = 0; closeSource() } })
watch(tab, closeSource)

function chat(question: string) {
  session.carryQuestion('/chat', question)
  void router.push('/chat')
}
</script>

<template>
  <main class="work-page experiment-page">
    <header class="page-heading"><h1>检索实验台</h1></header>
    <div class="experiment-layout">
      <ExperimentForm :model-value="options" :libraries="libraries" :selected="selected" :busy="running" :loading="loading"
        @scope="select" @run="run" @chat="chat" />
      <section class="work-panel experiment-output" aria-label="检索结果">
        <p v-if="error" class="form-error" role="alert">{{ error }}</p>
        <p v-if="step" class="form-notice" role="status">{{ step }}</p>
        <ExperimentCompare v-if="runs.length > 1" :runs="runs" :selected="tab" @change="tab = $event" />
        <ExperimentDetails v-if="result" :key="result.trace || `run-${tab}`" :run="result"
          @source="dialog?.open($event)" @edge="dialog?.openEdge($event, result.input.kb_ids)" />
        <div v-else-if="!running && !error" class="experiment-empty">
          <h2>检索结果</h2>
          <p class="muted">运行实验后，可查看各通道召回、同一候选集的重排名次和最终出处。</p>
        </div>
      </section>
    </div>
    <ExperimentSourceDialog ref="dialog" />
  </main>
</template>
