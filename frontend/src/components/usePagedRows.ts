import { onBeforeUnmount, ref, shallowRef } from 'vue'
import { PAGE_SIZE, type Page } from '../api/admin'
import { failure } from '../views/accountText'

/** 翻页或切换筛选时取消旧查询，只展示最新一页。 */
export function usePagedRows<T>(fetchPage: (offset: number, signal: AbortSignal) => Promise<Page<T>>) {
  const items = shallowRef<T[]>([])
  const total = ref(0)
  const offset = ref(0)
  const loading = ref(false)
  const error = ref('')
  let active = new AbortController()
  onBeforeUnmount(() => active.abort())

  async function load(next = offset.value, retainRows = false) {
    if (next < 0) return
    active.abort()
    active = new AbortController()
    const { signal } = active
    error.value = ''
    loading.value = true
    if (!retainRows) items.value = []
    try {
      const page = await fetchPage(next, signal)
      if (signal.aborted) return
      if (!page.items.length && next > 0 && page.total <= next) {
        await load(Math.max(0, Math.floor((page.total - 1) / PAGE_SIZE) * PAGE_SIZE))
        return
      }
      offset.value = next
      items.value = page.items
      total.value = page.total
    } catch (cause) {
      if (!signal.aborted) {
        offset.value = next
        total.value = 0
        items.value = []
        error.value = failure(cause)
      }
    } finally {
      if (!signal.aborted) loading.value = false
    }
  }

  return { items, total, offset, loading, error, load }
}
