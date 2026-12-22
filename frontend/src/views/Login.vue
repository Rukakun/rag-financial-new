<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue'
import { useRouter } from 'vue-router'
import { signIn } from '../api/account'
import { ApiError } from '../api/transport'
import { failure } from './accountText'

const router = useRouter()
const active = new AbortController()
const username = ref('')
const password = ref('')
const busy = ref(false)
const error = ref('')
onBeforeUnmount(() => active.abort())

async function submit() {
  if (busy.value || !username.value.trim()) return
  busy.value = true
  error.value = ''
  try {
    await signIn(username.value.trim(), password.value, active.signal)
    password.value = ''
    await router.replace('/chat')
  } catch (cause) {
    if (!active.signal.aborted) error.value = failure(cause,
      cause instanceof ApiError && cause.status === 401 ? '账号或密码不正确。' : undefined)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <main class="login-page">
    <section class="login-sheet" aria-labelledby="login-title">
      <h1 id="login-title">登录金融知识库</h1>
      <p class="muted">使用管理员分配的账号进入工作台。</p>
      <form class="form-stack" @submit.prevent="submit">
        <fieldset :disabled="busy" class="form-stack">
          <label>账号<input v-model="username" autocomplete="username" required maxlength="128" /></label>
          <label>密码<input v-model="password" type="password" autocomplete="current-password" required maxlength="128" /></label>
          <p v-if="error" class="form-error" role="alert">{{ error }}</p>
          <button class="action primary" type="submit">{{ busy ? '登录中…' : '登录' }}</button>
        </fieldset>
      </form>
    </section>
  </main>
</template>
