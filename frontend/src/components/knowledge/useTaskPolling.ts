import { onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import { cancelTask, readTask, type IngestTask } from '../../api/knowledge'
import { failure } from '../../views/accountText'
import { inProgress } from './knowledgeText'

/** 查询完成后再计时，切换详情时取消当前查询和下一次轮询。 */
export function useTaskPolling(id: string, onChange: () => void) {
  let active = new AbortController()
  let timer: ReturnType<typeof setTimeout> | undefined
  const task = shallowRef<IngestTask>()
  const error = ref('')
  const cancelling = ref(false)

  function stop() {
    clearTimeout(timer)
    active.abort()
  }

  async function refresh() {
    stop()
    active = new AbortController()
    const { signal } = active
    try {
      const next = await readTask(id, signal)
      const wasActive = !task.value || inProgress(task.value.status)
      task.value = next
      error.value = ''
      if (inProgress(next.status)) timer = setTimeout(refresh, 1000)
      else if (wasActive) onChange()
    } catch (cause) {
      if (!signal.aborted) {
        task.value = undefined
        error.value = failure(cause)
      }
    }
  }

  async function cancel() {
    if (!task.value || !inProgress(task.value.status) || cancelling.value) return
    stop()
    active = new AbortController()
    const { signal } = active
    cancelling.value = true
    error.value = ''
    try {
      const next = await cancelTask(id, signal)
      if (next) task.value = next
      onChange()
    } catch (cause) {
      if (signal.aborted) return
      await refresh()
      if (!active.signal.aborted && !error.value) error.value = failure(cause)
    } finally {
      cancelling.value = false
    }
  }

  onMounted(refresh)
  onBeforeUnmount(stop)
  return { task, error, cancelling, refresh, cancel }
}
