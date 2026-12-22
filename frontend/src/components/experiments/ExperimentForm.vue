<script setup lang="ts">
import { localChannels, topKChannels } from '../../api/experiments'
import type { Library } from '../../api/libraryAccess'
import LibraryPicker from '../knowledge/LibraryPicker.vue'
import type { ExperimentOptions } from './experimentOptions'
import { channelLabel } from './experimentText'

const options = defineModel<ExperimentOptions>({ required: true })
defineProps<{ libraries: Library[]; selected: string[]; busy: boolean; loading: boolean }>()
const emit = defineEmits<{ scope: [ids: string[]]; run: [compare: boolean]; chat: [question: string] }>()
</script>

<template>
  <section class="work-panel experiment-form" aria-labelledby="experiment-options">
    <h2 id="experiment-options">实验配置</h2>
    <form class="form-stack" @submit.prevent="emit('run', false)">
      <fieldset class="form-stack" :disabled="busy || loading">
        <p v-if="loading" role="status">正在读取可管理的知识库…</p>
        <LibraryPicker v-else :libraries="libraries" :selected="selected" @change="emit('scope', $event)" />
        <label>问题<textarea v-model="options.question" rows="3" maxlength="3000" required></textarea></label>
        <fieldset class="experiment-channel-options">
          <legend>召回通道</legend>
          <div class="check-list">
            <label v-for="channel in localChannels" :key="channel">
              <input v-model="options.channels" type="checkbox" :value="channel"> {{ channelLabel[channel] }}
            </label>
            <label><input v-model="options.web" type="checkbox"> MCP 联网</label>
          </div>
        </fieldset>
        <div class="experiment-fields">
          <label>模式
            <select v-model="options.mode"><option value="smart">智能</option><option value="fast">快速</option></select>
          </label>
          <label>HyDE
            <select v-model="options.hyde" :disabled="!options.channels.includes('dense')">
              <option value="auto">自动</option><option value="off">关闭</option><option value="on">开启</option>
            </select>
          </label>
          <label>图谱跳数
            <select v-model="options.graphHops" :disabled="!options.channels.includes('graph')">
              <option :value="null">一至两跳</option><option :value="1">一跳</option><option :value="2">两跳</option>
            </select>
          </label>
          <label>RRF k<input v-model.number="options.rrfK" type="number" min="1" max="1000" required></label>
          <label v-for="channel in topKChannels" :key="channel">
            {{ channelLabel[channel] }} TopK
            <input v-model.number="options.topK[channel]" type="number" min="1" max="100" required>
          </label>
        </div>
        <label class="inline-check"><input v-model="options.rerank" type="checkbox">启用 Rerank</label>
      </fieldset>
      <div class="experiment-form-actions">
        <button class="action primary" type="submit" :disabled="busy || loading || !selected.length || !options.question.trim()">运行实验</button>
        <button class="action" type="button" :disabled="busy || loading || !selected.length || !options.question.trim() || !options.channels.includes('dense')"
          @click="emit('run', true)">对比 HyDE 开关</button>
        <button class="text-action" type="button" :disabled="busy || !options.question.trim()"
          @click="emit('chat', options.question)">带到智能问答</button>
      </div>
    </form>
  </section>
</template>
