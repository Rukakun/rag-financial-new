import { defineStore } from 'pinia'
import { shallowRef } from 'vue'
import { refresh } from '../api/auth'
import type { Session, User } from '../types/api'

/** 身份和选库分别管理取消信号，切库不会打断共享的凭据轮换。 */
export const useSession = defineStore('session', () => {
  const current = shallowRef<Session>() // 仅驻留内存的身份
  const scope = shallowRef<readonly string[]>([]) // 当前选择的知识库
  let requests = new AbortController()
  let identity = new AbortController()
  let pending: Promise<void> | undefined
  let draft: { target: '/chat' | '/experiments'; question: string } | undefined

  function select(ids: string[]) {
    requests.abort()
    requests = new AbortController()
    scope.value = [...ids]
  }

  function reset(next?: Session) {
    identity.abort()
    identity = new AbortController()
    pending = undefined
    draft = undefined
    select([])
    current.value = next
  }

  /** 服务端返回本人账号变更时同步导航和选库。 */
  function updateUser(next: User) {
    const auth = current.value
    if (!auth || auth.user.id !== next.id) return
    if (!next.enabled) {
      reset()
      return
    }
    if (auth.user.role !== next.role || auth.user.group_ids.join() !== next.group_ids.join()) {
      draft = undefined
      select([])
    }
    current.value = { ...auth, user: next }
  }

  /** 同一身份只允许一次刷新，迟到的成功或失败都不能修改新身份。 */
  function renew() {
    const { signal } = identity
    const previous = current.value?.user
    pending ??= refresh(signal).then(next => {
      signal.throwIfAborted()
      if (previous && previous.id !== next.user.id) throw new Error('账号已切换')
      if (previous && (previous.role !== next.user.role ||
        previous.group_ids.join() !== next.user.group_ids.join())) {
        draft = undefined
        select([])
      }
      current.value = next
    }).catch(error => {
      if (!signal.aborted) reset()
      throw error
    }).finally(() => {
      if (!signal.aborted) pending = undefined
    })
    return pending
  }

  /** 两个页面间一次性交接问题，避免问题出现在地址和浏览器历史中。 */
  function carryQuestion(target: '/chat' | '/experiments', question: string) {
    draft = { target, question: question.trim() }
  }

  function takeQuestion(target: '/chat' | '/experiments') {
    if (draft?.target !== target) return ''
    const question = draft.question
    draft = undefined
    return question
  }

  return { current, scope, select, reset, renew, updateUser, carryQuestion, takeQuestion,
    requestSignal: () => requests.signal, identitySignal: () => identity.signal }
})
