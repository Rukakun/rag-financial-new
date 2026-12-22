<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { readGrants, readRule, saveGrants, saveRule, type Subject } from '../api/libraryAccess'
import { failure } from '../views/accountText'
import { changedGrants, documentDraft, documentRule, subjectKey, type PermissionDraft } from './permissionDraft'

interface NamedSubject extends Subject { label: string }
const props = defineProps<{ kbId: string; documentId?: string; subjects: NamedSubject[] }>()
const isDocument = computed(() => props.documentId !== undefined)
const active = new AbortController()
const baseline = ref<PermissionDraft>()
const draft = ref<PermissionDraft>()
const selected = ref('')
const loading = ref(false)
const saving = ref(false)
const review = ref(false)
const stale = ref(false)
const error = ref('')
const notice = ref('')
const reviewTitle = ref<HTMLElement>()
const names = computed(() => new Map(props.subjects.map(subject => [subjectKey(subject), subject.label])))
const available = computed(() => {
  const used = new Set(draft.value?.rows.map(subjectKey))
  return props.subjects.filter(subject => !used.has(subjectKey(subject)))
})
const delta = computed(() => compare(baseline.value, draft.value))

function compare(before?: PermissionDraft, after?: PermissionDraft) {
  const prevRows = isDocument.value && before?.mode === 'inherit' ? [] : before?.rows ?? []
  const nextRows = isDocument.value && after?.mode === 'inherit' ? [] : after?.rows ?? []
  const { added, removed, updated } = changedGrants(prevRows, nextRows)
  return { added, removed, updated, changed: !!(added.length || removed.length || updated.length ||
    (isDocument.value && before?.mode !== after?.mode)) }
}

function name(subject: Subject) { return names.value.get(subjectKey(subject)) ?? subject.subject_id }
function typeName(subject: Subject) { return subject.subject_type === 'user' ? '个人' : '用户组' }
async function readPolicy(): Promise<PermissionDraft> {
  const { kbId, documentId } = props
  return documentId ? documentDraft(await readRule(kbId, documentId, active.signal))
    : { mode: 'inherit', rows: await readGrants(kbId, active.signal) }
}

function setPolicy(next: PermissionDraft) {
  baseline.value = next
  draft.value = { mode: next.mode, rows: next.rows.map(row => ({ ...row })) }
  selected.value = ''
}

async function load() {
  loading.value = true
  stale.value = false
  error.value = ''
  notice.value = ''
  draft.value = undefined
  try { setPolicy(await readPolicy()) }
  catch (cause) { if (!active.signal.aborted) error.value = failure(cause) }
  finally { loading.value = false }
}
onMounted(load)
onBeforeUnmount(() => active.abort())

function add() {
  const subject = available.value.find(row => subjectKey(row) === selected.value)
  if (draft.value && subject && draft.value.rows.length < 200) {
    draft.value.rows.push({ subject_type: subject.subject_type, subject_id: subject.subject_id, level: 'read' })
    selected.value = ''
    notice.value = ''
  }
}

async function showReview() {
  notice.value = ''
  review.value = true
  await nextTick()
  reviewTitle.value?.focus()
}

async function save() {
  const next = draft.value
  if (!next || !delta.value.changed || !review.value || saving.value || stale.value) return
  saving.value = true
  error.value = ''
  notice.value = ''
  const { kbId, documentId } = props
  try {
    if (compare(baseline.value, await readPolicy()).changed) {
      stale.value = true
      error.value = '授权已被更新。请重新读取当前规则，再编辑和保存。'
      return
    }
    if (documentId) {
      const saved = await saveRule(kbId, documentId, documentRule(next), active.signal)
      if (!saved) throw new Error('接口响应为空。')
      setPolicy(documentDraft(saved))
    } else {
      const rows = await saveGrants(kbId, next.rows, active.signal)
      if (!rows) throw new Error('接口响应为空。')
      setPolicy({ mode: 'inherit', rows })
    }
    notice.value = '授权已保存。'
  } catch (cause) {
    if (!active.signal.aborted) error.value = failure(cause)
  } finally {
    review.value = false
    saving.value = false
  }
}
</script>

<template>
  <section class="detail-box" :aria-label="isDocument ? '文档访问权限' : '知识库授权'">
    <h3>{{ isDocument ? '文档访问权限' : '知识库授权' }}</h3>
    <p class="muted">{{ isDocument ? '允许名单只能收紧库权限。限制访问且名单为空时，仅系统管理员可以访问。' : '个人与用户组是独立的授权来源。撤销其中一项后，其他有效授权仍然生效。' }}</p>
    <p v-if="loading" class="empty-row" role="status">正在读取授权规则…</p>
    <p v-if="error" class="form-error work-banner" role="alert">{{ error }}</p>
    <button v-if="!loading && (!draft || stale)" class="action" type="button" @click="load">重新读取规则</button>
    <p v-if="notice" class="form-notice work-banner" role="status">{{ notice }}</p>
    <fieldset v-if="draft" class="form-stack" :disabled="review || saving || stale">
      <label v-if="isDocument" class="work-field">访问模式
        <select v-model="draft.mode"><option value="inherit">继承库权限</option><option value="restricted">仅允许名单内的主体</option></select>
      </label>
      <template v-if="!isDocument || draft.mode === 'restricted'">
        <div v-if="draft.rows.length" class="table-scroll">
          <table class="work-table" :aria-label="isDocument ? '允许名单' : '当前授权来源'">
            <thead><tr><th>授权来源</th><th>主体</th><th v-if="!isDocument">权限</th><th>操作</th></tr></thead>
            <tbody><tr v-for="(row, index) in draft.rows" :key="subjectKey(row)">
              <td>{{ typeName(row) }}</td><td :title="row.subject_id">{{ name(row) }}</td>
              <td v-if="!isDocument"><select v-model="row.level" :aria-label="`${name(row)}的权限`"><option value="read">读取</option><option value="manage">管理</option></select></td>
              <td><button class="action danger" type="button" :aria-label="`移除${name(row)}`" @click="draft.rows.splice(index, 1)">移除</button></td>
            </tr></tbody>
          </table>
        </div>
        <p v-else class="muted">{{ isDocument ? '允许名单为空。' : '暂无显式授权。' }}</p>
        <div class="form-grid">
          <label>个人或用户组
            <select v-model="selected" :disabled="!available.length || draft.rows.length >= 200">
              <option value="" disabled>{{ available.length ? '选择主体' : '暂无可选主体' }}</option>
              <option v-for="subject in available" :key="subjectKey(subject)" :value="subjectKey(subject)">{{ typeName(subject) }} · {{ subject.label }}</option>
            </select>
          </label>
          <button class="action" type="button" :disabled="!selected || draft.rows.length >= 200" @click="add">添加主体</button>
        </div>
      </template>
      <button type="button" class="action primary" :disabled="!delta.changed" @click="showReview">查看变更</button>
    </fieldset>
    <div v-if="review && draft" class="detail-box permission-review" aria-label="授权变更确认">
      <h3 ref="reviewTitle" tabindex="-1">确认授权变更</h3>
      <p v-if="isDocument">保存后：{{ draft.mode === 'inherit' ? '继承库权限' : '仅允许名单内的主体访问' }}</p>
      <p v-if="!isDocument && !draft.rows.length">将清空该库的全部显式授权。</p>
      <ul v-if="delta.added.length || delta.updated.length || delta.removed.length" class="review-list" tabindex="0" aria-label="变更明细">
        <li v-for="row in delta.added" :key="subjectKey(row)">新增 {{ typeName(row) }}「{{ name(row) }}」{{ isDocument ? '' : row.level === 'manage' ? '管理权限' : '读取权限' }}</li>
        <li v-for="row in delta.updated" :key="subjectKey(row)">将 {{ typeName(row) }}「{{ name(row) }}」改为{{ row.level === 'manage' ? '管理' : '读取' }}</li>
        <li v-for="row in delta.removed" :key="subjectKey(row)">移除 {{ typeName(row) }}「{{ name(row) }}」</li>
      </ul>
      <div class="row-actions">
        <button type="button" class="action primary" :disabled="saving" @click="save">{{ saving ? '保存中…' : '确认保存' }}</button>
        <button type="button" class="action" :disabled="saving" @click="review = false">继续编辑</button>
      </div>
    </div>
  </section>
</template>
