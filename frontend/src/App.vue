<script setup>
import { ref, reactive, computed, nextTick } from 'vue'
import { ElMessage } from 'element-plus'
import ProjectSidebar from './components/ProjectSidebar.vue'
import ChatWindow from './components/ChatWindow.vue'
import ControlPanel from './components/ControlPanel.vue'
import ProgressBar from './components/ProgressBar.vue'
import { createWebSocket, uploadDocument, startGeneration, getProjectFiles } from './api.js'

// ── 全局状态 ─────────────────────────────────────────────
const projects = ref([])
const currentProject = ref(null)        // 当前选中的项目
const progress = reactive({ stage: '', message: '', pct: 0 })
const messages = ref([])                // 对话消息列表
const isGenerating = ref(false)         // 是否正在生成
const files = reactive({ xmind: false, excel: false, xmindPath: '', excelPath: '' })
const pendingPause = ref(null)          // 当前等待用户回复的暂停数据
const acceptSuggestions = ref(true)     // 一键采纳开关

let ws = null

// ── 计算属性 ─────────────────────────────────────────────
const currentProjectId = computed(() => currentProject.value?.project_id || '')

// ── 方法 ────────────────────────────────────────────────

/** 新建项目：上传文档 */
async function handleUpload(file) {
  try {
    const result = await uploadDocument(file)
    ElMessage.success(`项目「${result.name}」创建成功`)
    await refreshProjects()
    // 自动选中新项目
    currentProject.value = { project_id: result.project_id, name: result.name, stage: 'uploaded', status: 'pending' }
    messages.value = []
    resetState()
    // 自动连接 WebSocket
    connectWebSocket()
  } catch (e) {
    ElMessage.error(`创建失败: ${e.message}`)
  }
}

/** 选中项目 */
async function handleSelectProject(project) {
  currentProject.value = project
  messages.value = []
  resetState()

  // 自动连接 WebSocket
  connectWebSocket()

  // 加载文件状态
  if (project.project_id) {
    try {
      const f = await getProjectFiles(project.project_id)
      files.xmind = f.xmind_exists
      files.excel = f.excel_exists
      files.xmindPath = f.xmind_path || ''
      files.excelPath = f.excel_path || ''
    } catch (e) { /* ignore */ }
  }
}

/** 开始生成 */
function handleStartGeneration() {
  if (!currentProjectId.value) {
    ElMessage.warning('请先选择一个项目')
    return
  }
  if (!ws || ws.readyState !== WebSocket.OPEN) {
    ElMessage.warning('WebSocket 未连接，请刷新页面')
    return
  }

  isGenerating.value = true
  messages.value = []
  pendingPause.value = null
  resetState()

  ws.send({ type: 'start', accept_suggestions: acceptSuggestions.value })
  addMessage('system', '已启动生成任务...')
}

/** 提交提问的答案 */
function handleSubmitAnswers(answers) {
  if (!ws) return
  ws.send({
    type: 'resume',
    response: { answers },
  })
  addMessage('user', '已提交答案')
  pendingPause.value = null
}

/** 提交建议的决策 */
function handleSubmitDecisions(decisions) {
  if (!ws) return
  ws.send({
    type: 'resume',
    response: { decisions },
  })
  addMessage('user', '已提交决策')
  pendingPause.value = null
}

/** 取消任务 */
function handleCancel() {
  if (ws) ws.send({ type: 'cancel' })
  isGenerating.value = false
  pendingPause.value = null
}

/** 连接 WebSocket */
function connectWebSocket() {
  if (!currentProjectId.value) return

  if (ws) ws.close()

  ws = createWebSocket(currentProjectId.value, {
    onMessage(data) {
      handleWsMessage(data)
    },
    onOpen() {
      console.log('[WS] opened for', currentProjectId.value)
    },
    onClose() {
      console.log('[WS] disconnected')
    },
  })
}

/** 处理 WebSocket 消息 */
function handleWsMessage(data) {
  const type = data.type

  if (type === 'progress') {
    progress.stage = data.stage || ''
    progress.message = data.message || ''
    progress.pct = data.progress_pct || 0
    // 不在对话中显示所有 progress，只显示阶段切换的关键消息
    if (data.stage && data.message &&
        (data.stage.includes('stage_1') || data.stage.includes('stage_2_5') ||
         data.stage.includes('stage_4_5') || data.stage === 'completed')) {
      addMessage('ai', data.message)
    }
  } else if (type === 'pause') {
    // 暂停等待用户输入
    pendingPause.value = data.data
    const pauseType = data.data?.type
    if (pauseType === 'questions') {
      const count = data.data?.questions?.length || 0
      addMessage('ai', `发现 ${count} 个需要确认的问题，请回答：`)
    } else if (pauseType === 'suggestions') {
      const count = data.data?.suggestions?.length || 0
      addMessage('ai', `建议补充 ${count} 条测试场景，请逐条决策：`)
    }
  } else if (type === 'complete') {
    isGenerating.value = false
    progress.pct = 100
    progress.message = '生成完成'
    addMessage('ai', '全部完成！XMind 和 Excel 已生成。')
    files.xmind = data.files?.xmind_exists || true
    files.excel = data.files?.excel_exists || true
    files.xmindPath = data.files?.xmind_path || ''
    files.excelPath = data.files?.excel_path || ''
    pendingPause.value = null
    // 刷新侧边栏状态
    refreshProjects()
  } else if (type === 'error') {
    isGenerating.value = false
    addMessage('error', data.message || '生成失败')
    pendingPause.value = null
    // 刷新侧边栏状态
    refreshProjects()
  } else if (type === 'heartbeat') {
    // 忽略
  }
}

/** 添加消息到对话 */
function addMessage(role, content) {
  messages.value.push({
    role,         // 'ai' | 'user' | 'system' | 'error'
    content,
    time: new Date().toLocaleTimeString(),
  })
  // 下次 DOM 更新后滚动到底部
  nextTick(() => {
    const el = document.querySelector('.chat-messages')
    if (el) el.scrollTop = el.scrollHeight
  })
}

/** 重置产出状态 */
function resetState() {
  progress.stage = ''
  progress.message = ''
  progress.pct = 0
  files.xmind = false
  files.excel = false
  files.xmindPath = ''
  files.excelPath = ''
  pendingPause.value = null
  isGenerating.value = false
}

/** 刷新项目列表 */
async function refreshProjects() {
  try {
    const data = await listProjects()
    projects.value = data || []
  } catch (e) { /* ignore */ }
}

/** 处理项目列表变化（ProjectSidebar 删除等操作后） */
function handleProjectsChanged(updatedProjects) {
  projects.value = updatedProjects
  // 如果当前项目被删除，清空选中
  if (currentProject.value && !updatedProjects.find(p => p.project_id === currentProject.value.project_id)) {
    currentProject.value = null
    messages.value = []
    resetState()
  }
}

// ── 生命周期 ─────────────────────────────────────────────
refreshProjects()

// 每 30 秒刷新一次项目列表
setInterval(refreshProjects, 30000)
</script>

<template>
  <div class="app-container">
    <!-- 侧边栏 -->
    <ProjectSidebar
      :projects="projects"
      :currentId="currentProjectId"
      @select="handleSelectProject"
      @upload="handleUpload"
      @projects-changed="handleProjectsChanged"
    />

    <!-- 主区域 -->
    <div class="main-area">
      <!-- 进度条 -->
      <ProgressBar
        :stage="progress.stage"
        :message="progress.message"
        :pct="progress.pct"
        :visible="isGenerating || progress.pct > 0"
      />

      <!-- 对话窗口 -->
      <ChatWindow
        :messages="messages"
        :pendingPause="pendingPause"
        :disabled="!isGenerating && !pendingPause"
        @submit-answers="handleSubmitAnswers"
        @submit-decisions="handleSubmitDecisions"
      />

      <!-- 底部控制栏 -->
      <ControlPanel
        :projectId="currentProjectId"
        :projectName="currentProject?.name || ''"
        :isGenerating="isGenerating"
        :acceptSuggestions="acceptSuggestions"
        :hasXmind="files.xmind"
        :hasExcel="files.excel"
        @update:acceptSuggestions="val => acceptSuggestions = val"
        @start="handleStartGeneration"
        @cancel="handleCancel"
      />
    </div>
  </div>
</template>

<style>
/* ── 全局样式 ──────────────────────────────────────────── */
* {
  margin: 0;
  padding: 0;
  box-sizing: border-box;
}

html, body, #app {
  height: 100%;
  font-family: 'Microsoft YaHei', 'PingFang SC', sans-serif;
  background: #f5f7fa;
}

.app-container {
  display: flex;
  height: 100vh;
  overflow: hidden;
}

.main-area {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
  background: #fff;
}
</style>
