<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { allPages, createUser, listGroups, resetPassword, updateUser, type Group, type UserChanges } from '../../api/admin'
import type { User } from '../../types/api'
import { useSession } from '../../stores/session'
import { failure, roleNames, validNewPassword } from '../accountText'

const props = defineProps<{ target?: User; reset?: boolean }>()
const emit = defineEmits<{ saved: [user?: User]; cancel: []; pending: [busy: boolean] }>()
const self = computed(() => useSession().current?.user.id === props.target?.id)
const active = new AbortController()
const username = ref('')
const password = ref('')
const role = ref<User['role']>(props.target?.role ?? 'user')
const enabled = ref(props.target?.enabled ?? true)
const groupIds = ref([...(props.target?.group_ids ?? [])])
const groups = ref<Group[]>([])
const loading = ref(false)
const groupsError = ref('')
const busy = ref(false)
const error = ref('')
const missingGroups = computed(() => groupIds.value.filter(id => !groups.value.some(group => group.id === id)))

async function loadGroups() {
  loading.value = true
  groupsError.value = ''
  try { groups.value = await allPages(listGroups, active.signal) }
  catch (cause) { if (!active.signal.aborted) groupsError.value = failure(cause) }
  finally { loading.value = false }
}

onMounted(() => { if (props.target && !props.reset) void loadGroups() })
onBeforeUnmount(() => active.abort())

function changes(target: User): UserChanges {
  const body: UserChanges = {}
  if (target.role !== role.value) body.role = role.value
  if (target.enabled !== enabled.value) body.enabled = enabled.value
  if ([...groupIds.value].sort().join() !== [...target.group_ids].sort().join()) body.group_ids = groupIds.value
  return body
}

async function submit() {
  if (busy.value || loading.value || groupsError.value) return
  const target = props.target
  if (!target && !username.value.trim()) {
    error.value = '请输入账号。'
    return
  }
  if ((!target || props.reset) && !validNewPassword(password.value)) {
    error.value = '初始密码或新密码须为 12 至 128 个字符。'
    return
  }
  const body = target && !props.reset ? changes(target) : undefined
  if (body && !Object.keys(body).length) {
    error.value = '请先修改角色、账号状态或用户组。'
    return
  }
  busy.value = true
  emit('pending', true)
  error.value = ''
  try {
    let created: User | undefined
    if (!target) created = await createUser({ username: username.value.trim(), password: password.value, role: role.value })
    else if (body) await updateUser(target.id, body)
    else await resetPassword(target.id, password.value)
    password.value = ''
    emit('saved', created)
  } catch (cause) {
    if (!active.signal.aborted) error.value = failure(cause)
  } finally {
    busy.value = false
    emit('pending', false)
  }
}
</script>

<template>
  <section class="detail-box" aria-labelledby="user-editor-title">
    <h3 id="user-editor-title">{{ reset ? '重置密码' : target ? '编辑账号' : '创建账号' }}</h3>
    <p v-if="target" class="detail-summary">{{ target.username }}<span v-if="self">（当前账号）</span></p>
    <p v-if="reset" class="muted">重置后，此账号的全部会话将失效。</p>
    <p v-if="loading" class="empty-row" role="status">正在读取用户组…</p>
    <p v-if="groupsError" class="form-error" role="alert">{{ groupsError }} <button type="button" class="text-action" @click="loadGroups">重新读取</button></p>
    <form class="form-stack" @submit.prevent="submit">
      <fieldset :disabled="busy" class="form-stack">
        <div v-if="!reset" class="form-grid">
          <label v-if="!target">账号<input v-model="username" required maxlength="128" autocomplete="off" /></label>
          <label>角色<select v-model="role"><option v-for="(label, key) in roleNames" :key="key" :value="key">{{ label }}</option></select></label>
        </div>
        <label v-if="!target || reset">{{ reset ? '新密码' : '初始密码' }}
          <input v-model="password" type="password" autocomplete="new-password" required minlength="12" maxlength="128" />
        </label>
        <template v-else>
          <label class="inline-check"><input v-model="enabled" type="checkbox" />启用账号</label>
          <p v-if="!enabled && target.enabled" class="muted">停用后，此账号的全部会话将失效。</p>
          <p v-if="self && enabled && role !== target.role" class="muted">降级当前账号后将离开系统管理。</p>
          <fieldset :disabled="loading || !!groupsError">
            <legend>所属用户组</legend>
            <div class="check-list">
              <label v-for="group in groups" :key="group.id">
                <input v-model="groupIds" type="checkbox" :value="group.id" :disabled="groupIds.length >= 100 && !groupIds.includes(group.id)" />{{ group.name }}
              </label>
              <label v-for="id in missingGroups" :key="id"><input v-model="groupIds" type="checkbox" :value="id" />{{ id }}</label>
              <span v-if="!loading && !groups.length && !missingGroups.length" class="muted">暂无用户组</span>
            </div>
          </fieldset>
        </template>
        <p v-if="error" class="form-error" role="alert">{{ error }}</p>
        <div class="row-actions">
          <button class="action primary" type="submit" :disabled="loading || !!groupsError">{{ reset ? '确认重置密码' : target ? '保存账号' : '创建账号' }}</button>
          <button class="action" type="button" @click="emit('cancel')">取消</button>
        </div>
      </fieldset>
    </form>
  </section>
</template>
