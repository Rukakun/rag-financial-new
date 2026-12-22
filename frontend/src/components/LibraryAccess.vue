<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import { allPages, listGroups, listUsers } from '../api/admin'
import { listLibraries, type Library, type Subject } from '../api/libraryAccess'
import { deleteLibrary } from '../api/knowledge'
import { useSession } from '../stores/session'
import { failure } from '../views/accountText'
import LibraryDocuments from './LibraryDocuments.vue'
import PermissionEditor from './PermissionEditor.vue'
import LibraryEditor from './knowledge/LibraryEditor.vue'

const props = defineProps<{ management?: boolean }>()
const store = useSession()
const isAdmin = computed(() => store.current?.user.role === 'system_admin')
const canCreate = computed(() => props.management &&
  (isAdmin.value || store.current?.user.role === 'knowledge_admin'))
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
const editor = ref<'create' | 'edit'>()
const deleting = ref(false)
const deleteError = ref('')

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

async function saved(id: string) {
  editor.value = undefined
  kbId.value = id
  await load()
}

async function remove() {
  const library = current.value
  if (!library?.can_manage || deleting.value) return
  const name = library.name || library.id
  if (!window.confirm(`删除「${name}」及其中的文档、切片和索引？已有来源引用将失效，删除后无法恢复。`)) return
  deleting.value = true
  deleteError.value = ''
  try {
    await deleteLibrary(library.id, active.signal)
    await load()
  } catch (cause) {
    if (!active.signal.aborted) {
      deleteError.value = failure(cause)
      await load()
    }
  } finally {
    deleting.value = false
  }
}

onMounted(() => { void load(); void loadSubjects() })
onBeforeUnmount(() => active.abort())
watch(kbId, () => { grants.value = false; editor.value = undefined })
watch(isAdmin, value => {
  if (value) void loadSubjects()
  else { subjects.value = undefined; grants.value = false }
})
</script>

<template>
  <section class="work-panel" aria-labelledby="library-access-title">
    <div class="section-heading">
      <h2 id="library-access-title">知识库与文档</h2>
      <div class="knowledge-actions">
        <button v-if="canCreate" class="action primary" type="button" :disabled="loading || deleting || !!editor" @click="editor = 'create'">新建知识库</button>
        <button class="action" type="button" :disabled="loading || deleting || !!editor" @click="load">重新读取知识库</button>
      </div>
    </div>
    <p v-if="deleteError" class="form-error work-banner" role="alert">{{ deleteError }}</p>
    <LibraryEditor v-if="editor === 'create' && canCreate" @saved="saved" @close="editor = undefined" />
    <p v-if="error" class="form-error work-banner" role="alert">{{ error }}</p>
    <p v-else-if="loading" class="empty-row" role="status">正在读取知识库…</p>
    <p v-else-if="!libraries.length" class="empty-row">当前账号没有可见知识库。</p>
    <div v-else :class="{ 'knowledge-workspace': management }">
      <nav v-if="management" class="knowledge-rail" aria-label="切换知识库">
        <button v-for="library in libraries" :key="library.id" type="button" :aria-pressed="library.id === kbId"
          :disabled="deleting || !!editor" @click="kbId = library.id; deleteError = ''">
          {{ library.name || library.id }}<small v-if="library.status === 'DELETING'">待清理</small>
        </button>
      </nav>
      <label v-else class="work-field">知识库
        <select v-model="kbId"><option v-for="library in libraries" :key="library.id" :value="library.id">{{ library.name || library.id }}</option></select>
      </label>
      <section v-if="current" :key="current.id" class="detail-box" aria-label="知识库详情">
        <div class="section-heading">
          <h3>{{ current.name || current.id }}</h3>
          <div class="knowledge-actions">
            <button v-if="current.status !== 'DELETING' && isAdmin && subjects" class="action" type="button" :aria-expanded="grants" @click="grants = !grants">{{ grants ? '收起库授权' : '编辑库授权' }}</button>
            <template v-if="management && current.can_manage">
              <button v-if="current.status !== 'DELETING'" class="action" type="button" :disabled="deleting || !!editor" @click="editor = 'edit'">编辑知识库</button>
              <button class="action danger" type="button" :disabled="deleting || !!editor" @click="remove">{{ current.status === 'DELETING' ? '重试清理' : '删除知识库' }}</button>
            </template>
          </div>
        </div>
        <p v-if="current.description" class="detail-summary">{{ current.description }}</p>
        <p v-if="management && current.status !== 'DELETING'" class="detail-summary muted">图谱{{ current.graph_enabled ? '已启用' : '未启用' }}</p>
        <p v-if="current.status === 'DELETING'" class="empty-row">该库已停止提供资料，仍有数据待清理。</p>
        <LibraryEditor v-if="editor === 'edit' && current.can_manage" :library="current" @saved="saved" @close="editor = undefined" />
        <p v-if="isAdmin && loadingSubjects" class="empty-row" role="status">正在读取授权主体…</p>
        <p v-if="isAdmin && subjectsError" class="form-error work-banner" role="alert">{{ subjectsError }} <button class="text-action" type="button" @click="loadSubjects">重新读取授权主体</button></p>
        <PermissionEditor v-if="current.status !== 'DELETING' && isAdmin && subjects && grants" :kb-id="current.id" :subjects="subjects" />
        <LibraryDocuments v-if="current.status !== 'DELETING'" :kb-id="current.id" :editable="isAdmin && !!subjects"
          :can-manage="!!management && current.can_manage" :graph-enabled="!!current.graph_enabled" :subjects="subjects ?? []" />
      </section>
    </div>
  </section>
</template>
