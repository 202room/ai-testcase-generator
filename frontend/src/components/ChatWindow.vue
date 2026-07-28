<script setup>
import { ref, watch, nextTick, computed } from 'vue'
import { ElMessage } from 'element-plus'

const props = defineProps({
  messages: { type: Array, default: () => [] },
  pendingPause: { type: Object, default: null },
  disabled: { type: Boolean, default: false },
})

const emit = defineEmits(['submit-answers', 'submit-decisions'])

// ── 问题回答状态 ─────────────────────────────────────────
const answerMap = ref({})     // { q1: '用户输入的答案' }

// ── 建议决策状态 ─────────────────────────────────────────
const decisionMap = ref({})   // { s1: 'accept' | 'reject' | 'modify' }
const modifyMap = ref({})     // { s1: '修改后的内容' }
const modifyingId = ref(null) // 当前正在修改的建议 ID

// ── 计算属性 ─────────────────────────────────────────────
const pauseType = computed(() => props.pendingPause?.type || '')
const questions = computed(() => props.pendingPause?.questions || [])
const suggestions = computed(() => props.pendingPause?.suggestions || [])

// 检查所有问题是否都已回答
const allQuestionsAnswered = computed(() => {
  if (pauseType.value !== 'questions') return false
  return questions.value.every(q => {
    const ans = answerMap.value[q.id]
    return ans && ans.trim().length > 0
  })
})

// ── 当暂停数据到来时，清空之前的回答/决策状态 ─────────────
watch(() => props.pendingPause, (newVal) => {
  if (newVal) {
    answerMap.value = {}
    decisionMap.value = {}
    modifyMap.value = {}
    modifyingId.value = null
    // 默认全部拒绝
    if (newVal.type === 'suggestions') {
      for (const s of (newVal.suggestions || [])) {
        decisionMap.value[s.id] = 'reject'
      }
    }
  }
})

// ── 方法 ─────────────────────────────────────────────────

function submitAnswers() {
  if (!allQuestionsAnswered.value) return
  const list = questions.value.map(q => ({
    id: q.id,
    question: q.question,
    answer: answerMap.value[q.id] || '',
  }))
  emit('submit-answers', list)
  answerMap.value = {}
}

function submitDecisions() {
  const list = suggestions.value.map(s => ({
    id: s.id,
    action: decisionMap.value[s.id] || 'reject',
    modified_content: decisionMap.value[s.id] === 'modify'
      ? (modifyMap.value[s.id] || s.content)
      : undefined,
  }))

  // 统计
  const accepted = list.filter(d => d.action === 'accept').length
  const rejected = list.filter(d => d.action === 'reject').length
  const modified = list.filter(d => d.action === 'modify').length

  emit('submit-decisions', list)
  ElMessage.success(`已提交: 采纳${accepted}条, 修改${modified}条, 拒绝${rejected}条`)
}

function setDecision(sid, action) {
  decisionMap.value[sid] = action
  if (action !== 'modify') {
    modifyingId.value = null
  }
}

function startModify(sid) {
  modifyingId.value = sid
  decisionMap.value[sid] = 'modify'
  if (!modifyMap.value[sid]) {
    modifyMap.value[sid] = suggestions.value.find(s => s.id === sid)?.content || ''
  }
}

function confirmModify(sid) {
  modifyingId.value = null
}

// ── 滚动 ─────────────────────────────────────────────────
const chatRef = ref(null)
watch(() => props.messages.length, () => {
  nextTick(() => {
    const el = chatRef.value
    if (el) el.scrollTop = el.scrollHeight
  })
})
</script>

<template>
  <div class="chat-window">
    <!-- 消息列表 -->
    <div class="chat-messages" ref="chatRef">
      <!-- 空状态 -->
      <div v-if="messages.length === 0 && !pendingPause" class="chat-empty">
        <div class="empty-icon">🤖</div>
        <p>选择项目，上传文档，开始生成</p>
      </div>

      <!-- 消息 -->
      <div
        v-for="(msg, i) in messages"
        :key="i"
        class="chat-msg"
        :class="'msg-' + msg.role"
      >
        <div class="msg-avatar">
          {{ msg.role === 'ai' ? '🤖' : msg.role === 'user' ? '👤' : msg.role === 'error' ? '⚠️' : '📢' }}
        </div>
        <div class="msg-bubble">
          <div class="msg-content">{{ msg.content }}</div>
          <div class="msg-time">{{ msg.time }}</div>
        </div>
      </div>

      <!-- 问题卡片（暂停状态） -->
      <div v-if="pauseType === 'questions'" class="pause-card questions-card">
        <div class="pause-card-header">
          <span>🤖 AI 有以下问题需要确认</span>
        </div>
        <div class="pause-card-body">
          <div
            v-for="q in questions"
            :key="q.id"
            class="question-item"
          >
            <div class="question-text">
              <strong>Q:</strong> {{ q.question }}
            </div>
            <div class="question-context" v-if="q.context">
              {{ q.context }}
            </div>
            <el-input
              v-model="answerMap[q.id]"
              type="textarea"
              :rows="2"
              placeholder="请输入你的回答..."
              @keydown.ctrl.enter="submitAnswers"
            />
          </div>
        </div>
        <div class="pause-card-footer">
          <el-button
            type="primary"
            :disabled="!allQuestionsAnswered"
            @click="submitAnswers"
          >
            提交答案 ({{ Object.values(answerMap).filter(v => v?.trim()).length }}/{{ questions.length }})
          </el-button>
          <span class="hint">Ctrl+Enter 快捷提交</span>
        </div>
      </div>

      <!-- 建议卡片（暂停状态） -->
      <div v-if="pauseType === 'suggestions'" class="pause-card suggestions-card">
        <div class="pause-card-header">
          <span>💡 AI 建议补充以下测试场景</span>
          <span class="badge">{{ suggestions.length }} 条</span>
        </div>
        <div class="pause-card-body">
          <div
            v-for="s in suggestions"
            :key="s.id"
            class="suggestion-item"
            :class="{
              'decision-accept': decisionMap[s.id] === 'accept',
              'decision-reject': decisionMap[s.id] === 'reject',
              'decision-modify': decisionMap[s.id] === 'modify',
            }"
          >
            <div class="sug-header">
              <span class="sug-index">#{{ s.id }}</span>
              <span class="sug-category">{{ s.category }}</span>
            </div>
            <div class="sug-content">{{ s.content }}</div>
            <div class="sug-reason" v-if="s.reason">
              <strong>原因：</strong>{{ s.reason }}
            </div>
            <div class="sug-position" v-if="s.position">
              <strong>位置：</strong>{{ s.position }}
            </div>

            <!-- 修改模式 -->
            <div v-if="modifyingId === s.id" class="modify-area">
              <el-input
                v-model="modifyMap[s.id]"
                type="textarea"
                :rows="2"
                placeholder="编辑建议内容..."
              />
              <el-button size="small" type="primary" @click="confirmModify(s.id)" style="margin-top:4px">
                确认修改
              </el-button>
            </div>

            <!-- 操作按钮 -->
            <div class="sug-actions">
              <el-button
                size="small"
                :type="decisionMap[s.id] === 'accept' ? 'success' : 'default'"
                @click="setDecision(s.id, 'accept')"
              >
                ✅ 采纳
              </el-button>
              <el-button
                size="small"
                :type="decisionMap[s.id] === 'reject' ? 'danger' : 'default'"
                @click="setDecision(s.id, 'reject')"
              >
                ❌ 拒绝
              </el-button>
              <el-button
                size="small"
                :type="decisionMap[s.id] === 'modify' ? 'warning' : 'default'"
                @click="startModify(s.id)"
              >
                ✏️ 修改
              </el-button>
            </div>
          </div>
        </div>
        <div class="pause-card-footer">
          <el-button type="primary" @click="submitDecisions">
            提交决策
          </el-button>
          <span class="stats">
            采纳: {{ Object.values(decisionMap).filter(v => v === 'accept').length }}
            | 修改: {{ Object.values(decisionMap).filter(v => v === 'modify').length }}
            | 拒绝: {{ Object.values(decisionMap).filter(v => v === 'reject').length }}
          </span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.chat-window {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.chat-messages {
  flex: 1;
  overflow-y: auto;
  padding: 20px 24px;
}

/* ── 空状态 ───────────────────────────────────────────── */
.chat-empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  height: 100%;
  color: #909399;
}

.empty-icon {
  font-size: 48px;
  margin-bottom: 12px;
}

.chat-empty p {
  font-size: 14px;
}

/* ── 消息气泡 ──────────────────────────────────────────── */
.chat-msg {
  display: flex;
  gap: 10px;
  margin-bottom: 16px;
}

.chat-msg.msg-ai .msg-bubble {
  background: #f0f6ff;
  border: 1px solid #d9ecff;
}

.chat-msg.msg-error .msg-bubble {
  background: #fef0f0;
  border: 1px solid #fde2e2;
}

.chat-msg.msg-system .msg-bubble {
  background: #f5f7fa;
  border: 1px solid #e4e7ed;
}

.chat-msg.msg-user .msg-bubble {
  background: #ecf5ff;
  border: 1px solid #d9ecff;
  margin-left: auto;
}

.msg-avatar {
  font-size: 20px;
  line-height: 1;
  flex-shrink: 0;
  margin-top: 4px;
}

.msg-bubble {
  max-width: 75%;
  padding: 10px 14px;
  border-radius: 10px;
  font-size: 14px;
  line-height: 1.6;
}

.msg-content {
  white-space: pre-wrap;
  word-break: break-word;
}

.msg-time {
  font-size: 11px;
  color: #a8abb2;
  margin-top: 4px;
  text-align: right;
}

/* ── 暂停卡片（通用） ──────────────────────────────────── */
.pause-card {
  background: #fff;
  border: 2px solid #409eff;
  border-radius: 10px;
  margin-top: 8px;
  overflow: hidden;
}

.pause-card-header {
  background: #ecf5ff;
  padding: 12px 16px;
  font-weight: 600;
  font-size: 14px;
  display: flex;
  align-items: center;
  gap: 8px;
}

.badge {
  background: #409eff;
  color: #fff;
  padding: 2px 8px;
  border-radius: 10px;
  font-size: 11px;
}

.pause-card-body {
  padding: 16px;
  max-height: 400px;
  overflow-y: auto;
}

.pause-card-footer {
  padding: 12px 16px;
  background: #fafafa;
  border-top: 1px solid #ebeef5;
  display: flex;
  align-items: center;
  gap: 12px;
}

.hint {
  font-size: 11px;
  color: #a8abb2;
}

.stats {
  font-size: 12px;
  color: #909399;
}

/* ── 问题卡片 ──────────────────────────────────────────── */
.question-item {
  margin-bottom: 16px;
  padding-bottom: 16px;
  border-bottom: 1px solid #f0f0f0;
}

.question-item:last-child {
  margin-bottom: 0;
  padding-bottom: 0;
  border-bottom: none;
}

.question-text {
  font-size: 14px;
  margin-bottom: 4px;
}

.question-context {
  font-size: 12px;
  color: #909399;
  margin-bottom: 8px;
  font-style: italic;
}

/* ── 建议卡片 ──────────────────────────────────────────── */
.suggestion-item {
  padding: 12px;
  margin-bottom: 10px;
  border: 1px solid #ebeef5;
  border-radius: 8px;
  transition: border-color .2s, background .2s;
}

.suggestion-item.decision-accept {
  border-color: #67c23a;
  background: #f0f9eb;
}

.suggestion-item.decision-reject {
  border-color: #f56c6c;
  background: #fef0f0;
  opacity: 0.7;
}

.suggestion-item.decision-modify {
  border-color: #e6a23c;
  background: #fdf6ec;
}

.sug-header {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
}

.sug-index {
  font-weight: 600;
  color: #409eff;
}

.sug-category {
  font-size: 11px;
  background: #ecf5ff;
  color: #409eff;
  padding: 1px 8px;
  border-radius: 4px;
}

.sug-content {
  font-size: 14px;
  margin-bottom: 4px;
}

.sug-reason,
.sug-position {
  font-size: 12px;
  color: #909399;
}

.sug-actions {
  margin-top: 8px;
  display: flex;
  gap: 6px;
}

.modify-area {
  margin-top: 8px;
}
</style>
