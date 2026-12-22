<script setup lang="ts">
import { documentStatus, inProgress, stageName, warningText } from './knowledgeText'
import { useTaskPolling } from './useTaskPolling'

const props = defineProps<{ taskId: string; showWarnings: boolean }>()
const emit = defineEmits<{ changed: [] }>()
const { task, error, cancelling, refresh, cancel } = useTaskPolling(props.taskId, () => emit('changed'))
</script>

<template>
  <section class="knowledge-task" aria-label="加工任务">
    <div class="section-heading">
      <h3>加工任务</h3>
      <button v-if="task && inProgress(task.status)" class="action danger" type="button" :disabled="cancelling" @click="cancel">取消任务</button>
    </div>
    <p v-if="error" class="form-error" role="alert">{{ error }}
      <button type="button" class="text-action" @click="refresh">重新读取任务</button>
    </p>
    <p v-else-if="!task" class="muted" role="status">正在读取任务…</p>
    <template v-if="task">
      <dl class="knowledge-facts">
        <div><dt>状态</dt><dd>{{ documentStatus(task.status) }}</dd></div>
        <div><dt>阶段</dt><dd>{{ stageName(task.stage) }}</dd></div>
        <div><dt>处理耗时</dt><dd>{{ task.elapsed_ms == null ? '—' : `${(task.elapsed_ms / 1000).toFixed(1)} 秒` }}</dd></div>
        <div><dt>任务 ID</dt><dd>{{ task.task_id }}</dd></div>
      </dl>
      <p v-if="task.error_code" class="form-error">{{ warningText(task.error_code) }}</p>
      <ul v-if="showWarnings && task.warnings.length" class="knowledge-warnings" aria-label="加工告警">
        <li v-for="warning in task.warnings" :key="warning">{{ warningText(warning) }}</li>
      </ul>
    </template>
  </section>
</template>
