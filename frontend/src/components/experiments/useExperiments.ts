import { onBeforeUnmount, onMounted, reactive, ref, shallowRef } from 'vue'
import { runExperiment, type ExperimentInput, type ExperimentResult } from '../../api/experiments'
import { listLibraries, type Library } from '../../api/libraryAccess'
import { ApiError } from '../../api/transport'
import { useSession } from '../../stores/session'
import { failure } from '../../views/accountText'
import { defaultOptions, experimentInput } from './experimentOptions'

export interface ExperimentRun {
  input: ExperimentInput
  elapsedMs: number
  result?: ExperimentResult
  error?: string
  trace: string
}

/** 实验选库、参数和对照结果随页面释放。 */
export function useExperiments() {
  const session = useSession()
  const active = new AbortController()
  const { signal } = active
  const options = reactive(defaultOptions(session.takeQuestion('/experiments')))
  const libraries = shallowRef<Library[]>([])
  const selected = ref<string[]>([])
  const runs = shallowRef<ExperimentRun[]>([])
  const loading = ref(true)
  const running = ref(false)
  const error = ref('')
  const step = ref('')

  async function loadLibraries(ids = [...session.scope]) {
    loading.value = true
    try {
      const rows = await listLibraries(signal)
      if (signal.aborted) return
      libraries.value = rows.filter(row => row.can_manage && row.status !== 'DELETING')
      selected.value = ids.filter(id => libraries.value.some(row => row.id === id))
    } catch (cause) {
      if (!signal.aborted) error.value = failure(cause)
    } finally { loading.value = false }
  }

  function select(ids: string[]) {
    selected.value = ids
    runs.value = []
    error.value = ''
  }

  async function execute(input: ExperimentInput) {
    const start = performance.now()
    try {
      const result = await runExperiment(input, signal)
      if (!signal.aborted) runs.value = [...runs.value, {
        input, result, trace: result.trace_id, elapsedMs: performance.now() - start,
      }]
    } catch (cause) {
      if (signal.aborted) return false
      const trace = cause instanceof ApiError ? cause.traceId : ''
      if (cause instanceof ApiError && [403, 404].includes(cause.status)) {
        runs.value = []
        error.value = failure(cause)
        await loadLibraries(selected.value)
        return false
      }
      runs.value = [...runs.value, { input, error: failure(cause), trace, elapsedMs: performance.now() - start }]
    }
    return !signal.aborted
  }

  async function run(compare: boolean) {
    if (running.value || loading.value) return
    error.value = ''
    let base: ExperimentInput
    try { base = experimentInput(options, selected.value) }
    catch (cause) { error.value = cause instanceof Error ? cause.message : '请检查输入。'; return }
    if (compare && !base.channels.includes('dense')) {
      error.value = 'HyDE 对比需要开启 Dense 通道。'
      return
    }
    const inputs: ExperimentInput[] = compare ? [{ ...base, hyde: 'off' }, { ...base, hyde: 'on' }] : [base]
    runs.value = []
    running.value = true
    try {
      for (const [index, input] of inputs.entries()) {
        step.value = `正在运行实验 ${index + 1} / ${inputs.length}`
        if (!await execute(input)) break
      }
    } finally {
      step.value = ''
      running.value = false
    }
  }

  onMounted(() => { void loadLibraries() })
  onBeforeUnmount(() => active.abort())
  return { session, options, libraries, selected, runs, loading, running, error, step, select, run }
}
