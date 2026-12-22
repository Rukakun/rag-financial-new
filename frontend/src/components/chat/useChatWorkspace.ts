import { computed, onBeforeUnmount, onMounted, ref, shallowRef } from 'vue'
import { createConversation, deleteConversation, listConversations, listTurns, type Conversation } from '../../api/conversations'
import { listLibraries, type Library } from '../../api/libraryAccess'
import { useSession } from '../../stores/session'
import type { Ask } from '../../types/api'
import { failure } from '../../views/accountText'
import { usePagedRows } from '../usePagedRows'
import { useChatStream } from './useChatStream'

/** 协调会话、选库与事件流。未发送的新会话仅保留在页面内。 */
export function useChatWorkspace() {
  const session = useSession()
  const lifetime = new AbortController()
  const current = shallowRef<Conversation>()
  const libraries = shallowRef<Library[]>([])
  const loadingLibraries = ref(true)
  const error = ref('')
  const submitting = ref(false)
  const deleting = ref(false)
  const { live, start, stop, clear } = useChatStream()
  const conversations = usePagedRows(listConversations)
  const turns = usePagedRows((offset, signal) => current.value
    ? listTurns(current.value.id, offset, signal)
    : Promise.resolve({ items: [], total: 0 }))
  const running = computed(() => live.value?.status === 'STREAMING' || live.value?.status === 'CONFIRMING')
  const busy = computed(() => submitting.value || deleting.value || running.value)

  async function loadLibraries() {
    loadingLibraries.value = true
    try {
      const rows = await listLibraries(lifetime.signal)
      if (lifetime.signal.aborted) return
      libraries.value = rows.filter(item => item.status !== 'DELETING')
      const allowed = permitted([...session.scope])
      if (allowed.length !== session.scope.length) select(allowed)
    } catch (cause) {
      if (!lifetime.signal.aborted) error.value = failure(cause)
    } finally { loadingLibraries.value = false }
  }

  function permitted(ids: string[]) {
    return ids.filter(id => libraries.value.some(item => item.id === id))
  }

  function select(ids: string[]) {
    clear()
    session.select(ids)
    void turns.load(0)
  }

  function open(conversation?: Conversation) {
    if (busy.value) return
    error.value = ''
    current.value = conversation
    if (conversation) select(permitted(conversation.kb_ids))
    else {
      clear()
      void turns.load(0)
    }
  }

  async function refresh() {
    clear()
    error.value = ''
    await Promise.all([loadLibraries(), conversations.load(0), turns.load(0)])
  }

  async function remove(conversation: Conversation) {
    if (busy.value || !window.confirm(`删除「${conversation.title}」及其问答记录？`)) return
    deleting.value = true
    error.value = ''
    try {
      await deleteConversation(conversation.id, lifetime.signal)
      if (current.value?.id === conversation.id) {
        current.value = undefined
        clear()
        void turns.load(0)
      }
      await conversations.load()
    } catch (cause) {
      if (!lifetime.signal.aborted) error.value = failure(cause)
    } finally { deleting.value = false }
  }

  function revoked(message: string) {
    clear()
    error.value = message
    void turns.load(0)
    void conversations.load(0)
    void loadLibraries()
  }

  async function send(body: Ask, accepted: () => void) {
    if (busy.value || loadingLibraries.value || !body.question.trim() || !body.kb_ids.length) return
    const { signal } = lifetime
    submitting.value = true
    error.value = ''
    try {
      current.value ??= await createConversation(body.kb_ids, signal)
      signal.throwIfAborted()
      if (!current.value) throw new Error('会话未创建')
      const id = current.value.id
      if (turns.offset.value) void turns.load(0)
      accepted()
      await start(id, body, revoked)
      if (!signal.aborted) await reloadAfterAnswer()
    } catch (cause) {
      if (!signal.aborted) error.value = failure(cause)
    } finally { submitting.value = false }
  }

  async function reloadAfterAnswer() {
    await Promise.all([conversations.load(0), turns.load(0)])
    const id = live.value?.id
    if (id && !turns.items.value.some(row => row.id === id)) clear()
  }

  onMounted(() => { void Promise.all([loadLibraries(), conversations.load(0)]) })
  onBeforeUnmount(() => lifetime.abort())
  return { session, current, libraries, error, loadingLibraries, live, running, busy,
    conversations, turns, select, open, refresh, remove, stop, send }
}
