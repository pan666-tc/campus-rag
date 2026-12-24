<template>
  <div class="chat-layout">
    <!-- 侧边栏：用户信息 + 历史 -->
    <aside class="sidebar">
      <div class="sidebar-top">
        <div class="logo">📚 公文通问答</div>
        <el-button text class="new-btn" @click="newConversation">＋ 新对话</el-button>
      </div>

      <div class="history-title">问答历史</div>
      <div class="history-list">
        <div v-for="h in historyList" :key="h.id"
             class="history-item"
             :class="{ active: h.id === activeHistoryId }"
             @click="selectHistory(h)">
          <div class="h-query">{{ h.query }}</div>
          <div class="h-meta">
            <span>{{ formatTime(h.createdAt) }}</span>
            <el-tag v-if="h.shouldReject" size="small" type="warning">拒答</el-tag>
            <el-tag v-else size="small" type="success">已答</el-tag>
          </div>
        </div>
        <div v-if="historyList.length === 0" class="history-empty">暂无历史记录</div>
      </div>

      <div class="sidebar-bottom">
        <span class="nick">{{ userStore.nickname }}</span>
        <el-button text type="danger" size="small" @click="handleLogout">退出</el-button>
      </div>
    </aside>

    <!-- 主区 -->
    <main class="main">
      <div class="messages" ref="messagesRef">
        <!-- 欢迎语 -->
        <div v-if="messages.length === 0" class="welcome">
          <h2>你好，有什么可以帮你？</h2>
          <p>可以询问校园公告里的各类办事事项，答案均带引用来源，可溯源。</p>
          <div class="examples">
            <el-tag v-for="e in examples" :key="e" class="example-tag"
                    @click="fillQuery(e)">{{ e }}</el-tag>
          </div>
        </div>

        <!-- 消息列表 -->
        <div v-for="msg in messages" :key="msg.id" class="msg-row" :class="msg.role">
          <div class="msg-bubble">
            <!-- 提问 -->
            <template v-if="msg.role === 'user'">
              <div class="msg-text">{{ msg.query }}</div>
            </template>

            <!-- 回答 -->
            <template v-else>
              <!-- 改写提示：口语问法被规范化后再检索时展示 -->
              <div v-if="showRewrite(msg)" class="rewrite-tip">
                <el-icon><Search /></el-icon>
                <span>已按规范问法检索：{{ msg.rewrittenQuery }}</span>
              </div>

              <!-- 拒答 -->
              <div v-if="msg.shouldReject" class="reject-box">
                <el-icon><WarningFilled /></el-icon>
                <span>{{ msg.answer || '暂无相关信息，无法回答该问题。' }}</span>
              </div>

              <!-- 正常答案 -->
              <template v-else>
                <div v-if="msg.streaming && !msg.answer" class="loading-text">
                  正在检索公文通…
                </div>
                <div v-else class="msg-text answer-text">{{ msg.answer }}<span
                  v-if="msg.streaming" class="cursor">▍</span></div>

                <!-- 置信度 -->
                <div v-if="!msg.streaming || msg.confidence != null" class="answer-meta">
                  <el-tag v-if="msg.confidence != null" size="small" :type="confidenceType(msg.confidence)">
                    置信度 {{ (msg.confidence ?? 0).toFixed(3) }}
                  </el-tag>
                  <el-tag v-if="msg.hallucinationRisk" size="small" type="danger">幻觉风险</el-tag>
                </div>
              </template>

              <!-- 引用溯源 -->
              <div v-if="citationsOf(msg).length > 0" class="citation-list">
                <div class="citation-title">引用来源</div>
                <div v-for="c in citationsOf(msg)" :key="c.refIdx + '-' + c.chunkId"
                     class="citation-card">
                  <span class="ref-idx">[{{ c.refIdx }}]</span>
                  <div class="citation-info">
                    <div class="citation-name">{{ c.title }}</div>
                    <div class="citation-sub">
                      {{ [c.publisher, c.source].filter(Boolean).join(' · ') }}
                    </div>
                  </div>
                </div>
              </div>
            </template>
          </div>
        </div>

        <!-- 加载中 -->
        <div v-if="loading" class="msg-row assistant">
          <div class="msg-bubble">
            <div class="loading-text">正在检索并生成答案…</div>
          </div>
        </div>
      </div>

      <!-- 输入区 -->
      <div class="input-area">
        <el-input v-model="query" type="textarea" :rows="2"
                  placeholder="输入你的问题，例如：推免复试的日程安排"
                  resize="none"
                  @keydown.enter.exact.prevent="sendQuery" />
        <el-button type="primary" size="large" :loading="loading"
                   :disabled="!query.trim() || streaming" @click="sendQuery">发送</el-button>
      </div>
      <div class="input-tip">按 Enter 发送，Shift+Enter 换行</div>
    </main>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { WarningFilled, Search } from '@element-plus/icons-vue'
import { useUserStore } from '@/stores/user'
import { chatStream, fetchHistory } from '@/api/chat'

const router = useRouter()
const userStore = useUserStore()

const query = ref('')
const loading = ref(false)
// 整个流式回答是否进行中：loading 只在"还没收到任何事件"时为 true，
// 单靠它挡不住并发提问，所以单独用一个标志
const streaming = ref(false)
const messages = ref([])
const messagesRef = ref(null)

const historyList = ref([])
const activeHistoryId = ref(null)

const examples = ['推免复试的日程安排', '国家励志奖学金的申请条件', '校园一卡通丢了怎么补办']

// 历史记录 → 消息列表（一条历史 = 一问一答）
let msgSeq = 0
function messagesFromHistory(list) {
  const result = []
  for (const h of list) {
    result.push({ id: `u-${++msgSeq}`, role: 'user', query: h.query })
    result.push({
      id: `a-${++msgSeq}`,
      role: 'assistant',
      query: h.query,
      rewrittenQuery: h.rewrittenQuery,
      answer: h.answer,
      confidence: h.confidence,
      shouldReject: h.shouldReject,
      hallucinationRisk: h.hallucinationRisk,
      citations: parseJson(h.citations),
      retrieved: parseJson(h.retrieved)
    })
  }
  return result
}

/** 只有真的改写过（与原问题不同）才展示提示，避免每条都刷一行 */
function showRewrite(msg) {
  return !!msg.rewrittenQuery && msg.rewrittenQuery !== msg.query
}

function parseJson(v) {
  if (!v) return []
  if (Array.isArray(v)) return v
  try {
    const parsed = JSON.parse(v)
    return Array.isArray(parsed) ? parsed : []
  } catch {
    return []
  }
}

function citationsOf(msg) {
  return parseJson(msg.citations)
}

function confidenceType(conf) {
  if (conf == null) return 'info'
  if (conf >= 0.9) return 'success'
  if (conf >= 0.8) return 'warning'
  return 'info'
}

async function loadHistory() {
  try {
    historyList.value = await fetchHistory()
  } catch (e) {
    historyList.value = []
  }
}

function selectHistory(h) {
  activeHistoryId.value = h.id
  messages.value = messagesFromHistory([h])
  scrollToBottom()
}

function newConversation() {
  activeHistoryId.value = null
  messages.value = []
  query.value = ''
}

function fillQuery(e) {
  query.value = e
}

async function sendQuery() {
  const q = query.value.trim()
  if (!q || streaming.value) return

  // 用户消息先上屏
  messages.value.push({ id: `u-${++msgSeq}`, role: 'user', query: q })
  query.value = ''

  // 助手消息先建空壳，答案靠流式增量填进去
  const assistant = reactive({
    id: `a-${++msgSeq}`,
    role: 'assistant',
    query: q,
    rewrittenQuery: '',
    answer: '',
    confidence: null,
    shouldReject: false,
    hallucinationRisk: false,
    citations: [],
    retrieved: [],
    streaming: true
  })
  messages.value.push(assistant)
  loading.value = true
  streaming.value = true
  scrollToBottom()

  try {
    await chatStream({ query: q, topK: 5, threshold: 0.95 }, (ev) => {
      // 任何事件到达就撤掉独立的"加载中"气泡，改由气泡内部提示
      loading.value = false
      switch (ev.type) {
        case 'meta':
          // rewrite 候选还没定，等 retrieval 事件给最终实际检索问法
          break
        case 'retrieval':
          assistant.rewrittenQuery = ev.rewritten_query
          assistant.confidence = ev.confidence
          break
        case 'delta':
          assistant.answer += ev.text
          scrollToBottom()
          break
        case 'reject':
          assistant.answer = ev.answer
          assistant.shouldReject = true
          assistant.hallucinationRisk = true
          assistant.confidence = ev.confidence
          break
        case 'done':
          assistant.answer = ev.answer || assistant.answer
          assistant.citations = ev.citations || []
          assistant.retrieved = ev.retrieved || []
          assistant.confidence = ev.confidence
          assistant.shouldReject = ev.should_reject
          assistant.hallucinationRisk = ev.hallucination_risk
          assistant.rewrittenQuery = ev.rewritten_query || assistant.rewrittenQuery
          break
        case 'history':
          activeHistoryId.value = ev.id
          loadHistory()
          break
        case 'error':
          assistant.answer = `生成失败：${ev.message}`
          assistant.shouldReject = true
          break
      }
    })
  } catch (e) {
    if (e.status === 401) {
      // token 失效：清登录态回登录页
      userStore.logout()
      router.push('/login')
      return
    }
    assistant.answer = '请求失败，请稍后重试。'
    assistant.shouldReject = true
  } finally {
    assistant.streaming = false
    loading.value = false
    streaming.value = false
    await loadHistory()
    scrollToBottom()
  }
}

function scrollToBottom() {
  nextTick(() => {
    const el = messagesRef.value
    if (el) el.scrollTop = el.scrollHeight
  })
}

function formatTime(t) {
  if (!t) return ''
  // LocalDateTime 序列化可能为 "2026-12-24T10:30:00"
  return String(t).replace('T', ' ').slice(5, 16)
}

function handleLogout() {
  userStore.logout()
  router.push('/login')
}

onMounted(() => {
  loadHistory()
})
</script>

<style scoped>
.chat-layout {
  display: flex;
  height: 100vh;
  background: #f5f7fb;
}

/* 侧边栏 */
.sidebar {
  width: 280px;
  background: #1f2937;
  color: #e5e7eb;
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
}

.sidebar-top {
  padding: 18px 16px 10px;
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.logo {
  font-size: 16px;
  font-weight: 600;
}

.new-btn {
  color: #93c5fd;
}

.history-title {
  padding: 8px 16px;
  font-size: 12px;
  color: #9ca3af;
  letter-spacing: 1px;
}

.history-list {
  flex: 1;
  overflow-y: auto;
  padding: 0 8px;
}

.history-item {
  padding: 10px 12px;
  border-radius: 8px;
  cursor: pointer;
  margin-bottom: 4px;
}

.history-item:hover {
  background: #374151;
}

.history-item.active {
  background: #2563eb;
}

.h-query {
  font-size: 13px;
  color: #f3f4f6;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.h-meta {
  margin-top: 4px;
  font-size: 11px;
  color: #cbd5e1;
  display: flex;
  align-items: center;
  gap: 6px;
}

.history-empty {
  padding: 20px 12px;
  font-size: 12px;
  color: #9ca3af;
  text-align: center;
}

.sidebar-bottom {
  padding: 12px 16px;
  border-top: 1px solid #374151;
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.nick {
  font-size: 13px;
  color: #e5e7eb;
}

/* 主区 */
.main {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.messages {
  flex: 1;
  overflow-y: auto;
  padding: 24px 16%;
}

.welcome {
  text-align: center;
  margin-top: 18vh;
  color: #374151;
}

.welcome h2 {
  font-size: 26px;
  margin-bottom: 10px;
}

.welcome p {
  color: #6b7280;
  margin-bottom: 20px;
}

.examples {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  justify-content: center;
}

.example-tag {
  cursor: pointer;
}

/* 消息气泡 */
.msg-row {
  display: flex;
  margin-bottom: 18px;
}

.msg-row.user {
  justify-content: flex-end;
}

.msg-bubble {
  max-width: 78%;
  border-radius: 14px;
  padding: 12px 16px;
  line-height: 1.7;
  font-size: 14px;
}

.msg-row.user .msg-bubble {
  background: #2563eb;
  color: #fff;
}

.msg-row.assistant .msg-bubble {
  background: #fff;
  border: 1px solid #e5e7eb;
  color: #1f2937;
}

.answer-text {
  white-space: pre-wrap;
  word-break: break-word;
}

.answer-meta {
  margin-top: 10px;
  display: flex;
  gap: 8px;
}

/* 改写提示 */
.rewrite-tip {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: #2563eb;
  background: #eff6ff;
  border: 1px solid #bfdbfe;
  border-radius: 6px;
  padding: 5px 9px;
  margin-bottom: 10px;
}

.reject-box {
  display: flex;
  gap: 8px;
  align-items: flex-start;
  color: #92400e;
  background: #fffbeb;
  border: 1px solid #fde68a;
  border-radius: 8px;
  padding: 10px 12px;
}

.loading-text {
  color: #6b7280;
  font-style: italic;
}

.cursor {
  color: #2563eb;
  animation: blink 1s step-end infinite;
}

@keyframes blink {
  50% {
    opacity: 0;
  }
}

/* 引用 */
.citation-list {
  margin-top: 14px;
  border-top: 1px dashed #e5e7eb;
  padding-top: 12px;
}

.citation-title {
  font-size: 12px;
  color: #6b7280;
  margin-bottom: 8px;
}

.citation-card {
  display: flex;
  gap: 8px;
  padding: 8px 10px;
  background: #f9fafb;
  border-radius: 8px;
  margin-bottom: 6px;
}

.ref-idx {
  color: #2563eb;
  font-weight: 600;
  font-size: 13px;
  flex-shrink: 0;
}

.citation-name {
  font-size: 13px;
  color: #1f2937;
}

.citation-sub {
  font-size: 12px;
  color: #6b7280;
  margin-top: 2px;
}

/* 输入区 */
.input-area {
  display: flex;
  gap: 10px;
  padding: 14px 16% 6px;
  align-items: flex-end;
}

.input-area .el-textarea {
  flex: 1;
}

.input-tip {
  text-align: center;
  font-size: 11px;
  color: #9ca3af;
  padding-bottom: 10px;
}
</style>
