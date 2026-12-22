<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { allPages, listGroups, listUsers } from '../api/admin'
import { listLibraries, type Library, type Subject } from '../api/libraryAccess'
import { useSession } from '../stores/session'
import { failure } from '../views/accountText'
import LibraryDocuments from './LibraryDocuments.vue'
import PermissionEditor from './PermissionEditor.vue'

const store = useSession()
const isAdmin = computed(() => store.current?.user.role === 'system_admin')
const active = new AbortController()
const libraries = shallowRef<Library[]>([])
const subjects = shallowRef<(Subject & { label: string })[]>()
const kbId = ref('')
const loading = ref(false)
const loadingSubjects = ref(false)
const error = ref('')
const subjectsError = ref('')
const current = computed(() => libraries.value.find(library => library.id === kbId.value))
const grants = ref(false)

async function load() {
  if (loading.value) return
  loading.value = true
  error.value = ''
  libraries.value = []
  try {
    libraries.value = await listLibraries(active.signal)
    if (!libraries.value.some(library => library.id === kbId.value)) kbId.value = libraries.value[0]?.id ?? ''
  } catch (cause) {
    if (!active.signal.aborted) error.value = failure(cause)
  } finally {
    loading.value = false
  }
}

async function loadSubjects() {
  if (!isAdmin.value || loadingSubjects.value) return
  loadingSubjects.value = true
  subjectsError.value = ''
  try {
    const [users, groups] = await Promise.all([allPages(listUsers, active.signal), allPages(listGroups, active.signal)])
    if (isAdmin.value) subjects.value = [
      ...users.map(user => ({ subject_type: 'user' as const, subject_id: user.id, label: user.username })),
      ...groups.map(group => ({ subject_type: 'group' as const, subject_id: group.id, label: group.name })),
    ]
  } catch (cause) {
    if (!active.signal.aborted) subjectsError.value = failure(cause)
  } finally {
    loadingSubjects.value = false
  }
}

onMounted(() => { void load(); void loadSubjects() })
onBeforeUnmount(() => active.abort())
watch(kbId, () => { grants.value = false })
watch(isAdmin, value => {
  if (value) void loadSubjects()
  else { subjects.value = undefined; grants.value = false }
})
</script>

<template>
  <section class="work-panel" aria-labelledby="library-access-title">
    <div class="section-heading">
      <h2 id="library-access-title">知识库与文档</h2>
      <button class="action" type="button" :disabled="loading" @click="load">重新读取知识库</button>
    </div>
    <p v-if="error" class="form-error work-banner" role="alert">{{ error }}</p>
    <p v-else-if="loading" class="empty-row" role="status">正在读取知识库…</p>
    <p v-else-if="!libraries.length" class="empty-row">当前账号没有可见知识库。</p>
    <template v-else>
      <label class="work-field">知识库
        <select v-model="kbId"><option v-for="library in libraries" :key="library.id" :value="library.id">{{ library.name || library.id }}</option></select>
      </label>
      <section v-if="current" :key="current.id" class="detail-box" aria-label="知识库详情">
        <div class="section-heading">
          <h3>{{ current.name || current.id }}</h3>
          <button v-if="isAdmin && subjects" class="action" type="button" :aria-expanded="grants" @click="grants = !grants">{{ grants ? '收起库授权' : '编辑库授权' }}</button>
        </div>
        <p v-if="current.description" class="detail-summary">{{ current.description }}</p>
        <p v-if="isAdmin && loadingSubjects" class="empty-row" role="status">正在读取授权主体…</p>
        <p v-if="isAdmin && subjectsError" class="form-error work-banner" role="alert">{{ subjectsError }} <button class="text-action" type="button" @click="loadSubjects">重新读取授权主体</button></p>
        <PermissionEditor v-if="isAdmin && subjects && grants" :kb-id="current.id" :subjects="subjects" />
        <LibraryDocuments :kb-id="current.id" :editable="isAdmin && !!subjects" :subjects="subjects ?? []" />
      </section>
    </template>
  </section>
</template>
