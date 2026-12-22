<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { changePassword, loadProfile, signOut } from '../api/account'
import { ApiError } from '../api/transport'
import { useSession } from '../stores/session'
import { failure, roleNames, validNewPassword } from './accountText'

const store = useSession()
const router = useRouter()
const active = new AbortController()
const user = computed(() => store.current?.user)
const oldPassword = ref('')
const newPassword = ref('')
const confirmPassword = ref('')
const busy = ref(false)
const loadError = ref('')
const error = ref('')

async function reload() {
  loadError.value = ''
  try { await loadProfile(active.signal) }
  catch (cause) { if (!active.signal.aborted) loadError.value = failure(cause) }
}
onMounted(reload)
onBeforeUnmount(() => active.abort())

async function finish(operation: () => Promise<void>, password = false) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    await operation()
    if (!active.signal.aborted) await router.replace('/login')
  } catch (cause) {
    if (!active.signal.aborted) error.value = failure(cause,
      password && cause instanceof ApiError && cause.status === 401 ? '当前密码不正确。' : undefined)
  } finally {
    busy.value = false
  }
}

function submit() {
  if (!validNewPassword(newPassword.value)) {
    error.value = '新密码须为 12 至 128 个字符。'
    return
  }
  if (newPassword.value !== confirmPassword.value) {
    error.value = '两次输入的新密码不一致。'
    return
  }
  void finish(() => changePassword(oldPassword.value, newPassword.value), true)
}
</script>

<template>
  <main v-if="user" class="work-page profile-page">
    <div class="page-heading"><h1>个人中心</h1><button class="action" type="button" :disabled="busy" @click="finish(signOut)">退出登录</button></div>
    <p v-if="loadError" class="form-error" role="alert">{{ loadError }} <button type="button" class="text-action" @click="reload">重新读取</button></p>
    <dl class="profile-facts">
      <div><dt>账号</dt><dd>{{ user.username }}</dd></div>
      <div><dt>角色</dt><dd>{{ roleNames[user.role] }}</dd></div>
    </dl>
    <section class="work-panel" aria-labelledby="password-title">
      <h2 id="password-title">修改密码</h2>
      <p class="muted">修改后，所有设备上的会话都会退出。</p>
      <form class="form-stack" @submit.prevent="submit">
        <fieldset class="form-stack" :disabled="busy">
          <label>当前密码<input v-model="oldPassword" type="password" autocomplete="current-password" required maxlength="128" /></label>
          <label>新密码<input v-model="newPassword" type="password" autocomplete="new-password" minlength="12" maxlength="128" required /></label>
          <label>确认新密码<input v-model="confirmPassword" type="password" autocomplete="new-password" minlength="12" maxlength="128" required /></label>
          <p v-if="error" class="form-error" role="alert">{{ error }}</p>
          <button class="action primary" type="submit">修改密码</button>
        </fieldset>
      </form>
    </section>
  </main>
</template>
