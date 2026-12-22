<script setup lang="ts">
import { computed, nextTick, ref, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'
import { PAGE_SIZE } from '../api/admin'
import { historyCitation, type Citation, type Conversation } from '../api/conversations'
import ChatAnswer from '../components/chat/ChatAnswer.vue'
import ChatComposer from '../components/chat/ChatComposer.vue'
import ChatHistory from '../components/chat/ChatHistory.vue'
import { useChatWorkspace } from '../components/chat/useChatWorkspace'
import LibraryPicker from '../components/knowledge/LibraryPicker.vue'
import SourceEvidence from '../components/knowledge/SourceEvidence.vue'
import WorkPagination from '../components/WorkPagination.vue'
import { allowed } from '../router/guard'
import '../styles/chat.css'

const chat = useChatWorkspace()
const { session, current, libraries, error, loadingLibraries, live, running, busy } = chat
const router = useRouter()
const initialQuestion = session.takeQuestion('/chat')
const canExperiment = computed(() => allowed('/experiments', session.current?.user.role))
const { items: conversations, offset: historyOffset, total: historyTotal, loading: historyLoading, error: historyError } = chat.conversations
const { items: turns, offset, total, loading, error: turnsError } = chat.turns
const historyOpen = ref(!window.matchMedia('(max-width: 950px)').matches)
const sourceOpen = ref(!window.matchMedia('(max-width: 1100px)').matches)
const sourceHeading = ref<HTMLElement>()
const source = shallowRef<{ citation: Citation; kbId?: string; key: string }>()
const title = computed(() => conversations.value.find(row => row.id === current.value?.id)?.title ?? current.value?.title ?? '新建会话')
const ordered = computed(() => [...turns.value].reverse())
const saved = computed(() => turns.value.find(item => item.id === live.value?.id))
const showLive = computed(() => !!live.value && !offset.value)
watch(() => [session.scope, current.value?.id, offset.value], () => { source.value = undefined })

function open(row?: Conversation) {
  chat.open(row)
  if (window.matchMedia('(max-width: 950px)').matches) historyOpen.value = false
}

async function showSource(citation: Citation, ids: string[], turnId: string) {
  source.value = { citation, kbId: ids.length === 1 ? ids[0] : undefined, key: turnId + ':' + citation.n }
  sourceOpen.value = true
  await nextTick()
  sourceHeading.value?.focus()
}

function refresh() {
  source.value = undefined
  void chat.refresh()
}

function setTurnPage(page: number) {
  source.value = undefined
  void chat.turns.load(page)
}

function experiment(question: string) {
  session.carryQuestion('/experiments', question)
  void router.push('/experiments')
}
</script>

<template>
  <main class="work-page chat-page" @keydown.esc="sourceOpen ? sourceOpen = false : historyOpen = false">
    <header class="page-heading">
      <h1>智能问答</h1>
      <div class="chat-options">
        <button type="button" class="action" aria-controls="chat-history" :aria-expanded="historyOpen"
          @click="historyOpen = !historyOpen">{{ historyOpen ? '收起会话' : '会话记录' }}</button>
        <button type="button" class="action" aria-controls="chat-sources" :aria-expanded="sourceOpen"
          @click="sourceOpen = !sourceOpen">{{ sourceOpen ? '收起来源' : '查看来源' }}</button>
        <button type="button" class="action" :disabled="busy || loading" @click="refresh">刷新历史</button>
      </div>
    </header>
    <p v-if="error" class="form-error work-banner" role="alert">{{ error }}</p>
    <div class="chat-layout" :class="{ 'with-history': historyOpen, 'with-source': sourceOpen }">
      <aside id="chat-history" v-if="historyOpen" class="chat-side chat-history-panel">
        <ChatHistory :items="conversations" :active="current?.id" :offset="historyOffset" :total="historyTotal"
          :loading="historyLoading" :busy="busy || loadingLibraries" :error="historyError"
          @open="open" @remove="chat.remove" @page="chat.conversations.load($event)" />
      </aside>
      <section class="chat-main" aria-labelledby="chat-title">
        <div class="chat-scope">
          <h2 id="chat-title">{{ title }}</h2>
          <p v-if="loadingLibraries" role="status">正在读取知识库…</p>
          <LibraryPicker v-else :libraries="libraries" :selected="session.scope"
            :disabled="busy && !running" @change="chat.select" />
        </div>
        <div class="chat-transcript">
          <p v-if="turnsError" class="form-error" role="alert">{{ turnsError }}</p>
          <p v-else-if="loading && !live" role="status">正在读取问答…</p>
          <p v-else-if="!ordered.length && !live" class="chat-empty">
            {{ session.scope.length ? '输入问题，回答会标出对应来源。' : '选择要查询的知识库后开始提问。' }}
          </p>
          <WorkPagination v-if="total > PAGE_SIZE" :offset="offset" :total="total" :loading="loading || busy" @page="setTurnPage" />
          <template v-for="turn in ordered" :key="turn.id">
            <ChatAnswer v-if="!showLive || turn.id !== live?.id"
              :question="turn.question" :answer="turn.answer" :status="turn.status" :trace="turn.trace_id"
              :kind="turn.kind" :citations="turn.citations.map(historyCitation)"
              @source="showSource($event, turn.kb_ids, turn.id)" />
          </template>
          <ChatAnswer v-if="live && showLive" :question="live.question" :answer="saved?.answer || live.answer"
            :status="live.status" :trace="live.trace" :live="live" :kind="saved?.kind"
            :citations="saved?.status === 'COMPLETED' ? saved.citations.map(historyCitation) : live.citations"
            @source="showSource($event, saved?.kb_ids ?? [...session.scope], live.id)" />
        </div>
        <ChatComposer :kb-ids="session.scope" :loading="loadingLibraries" :busy="busy"
          :running="live?.status === 'STREAMING'" :initial-question="initialQuestion" :can-experiment="canExperiment"
          @send="chat.send" @stop="chat.stop" @experiment="experiment" />
      </section>
      <aside id="chat-sources" v-if="sourceOpen" class="chat-side chat-source-panel">
        <div class="section-heading">
          <h2 ref="sourceHeading" tabindex="-1">来源核对</h2>
        </div>
        <SourceEvidence v-if="source" :key="source.key" :source="source.citation" :kb-id="source.kbId"
          @close="source = undefined" />
        <p v-else class="empty-row">点击回答里的编号查看出处。</p>
      </aside>
    </div>
  </main>
</template>
