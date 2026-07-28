<script setup>
import { ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { listProjects } from '../api.js'

const props = defineProps({
  projects: { type: Array, default: () => [] },
  currentId: { type: String, default: '' },
})

const emit = defineEmits(['select', 'upload', 'projects-changed'])

const uploadVisible = ref(false)
const uploadRef = ref(null)

// ── 状态映射 ─────────────────────────────────────────────
const statusColors = {
  completed: '#67c23a',
  running: '#409eff',
  waiting_user: '#e6a23c',
  paused: '#e6a23c',
  failed: '#f56c6c',
  pending: '#c0c4cc',
}

const statusLabels = {
  uploaded: '已上传',
  running: '进行中',
  waiting_user: '等待回复',
  completed: '已完成',
  failed: '失败',
  pending: '等待中',
}

const stageLabels = {
  stage_0_init: '初始化',
  stage_0_5: '模块识别',
  stage_1: '需求解读',
  stage_2: '生成脑图',
  stage_2_1: '校验脑图',
  stage_2_5: '建议补充',
  stage_3: '确认脑图',
  stage_4: '生成用例',
  stage_4_1: '校验用例',
  stage_4_5: '建议补充',
  stage_5: '确认用例',
  stage_6: '进化学习',
  completed: '已完成',
  failed: '失败',
}

// ── 新建项目 ─────────────────────────────────────────────
function handleUploadClick() {
  uploadRef.value?.click()
}

function handleFileChange(e) {
  const file = e.target.files?.[0]
  if (!file) return
  emit('upload', file)
  uploadVisible.value = false
  // 重置 input 以便重复上传同一文件
  e.target.value = ''
}

// ── 刷新列表 ─────────────────────────────────────────────
async function handleRefresh() {
  try {
    const data = await listProjects()
    emit('projects-changed', data || [])
    ElMessage.success('列表已刷新')
  } catch (e) {
    ElMessage.error('刷新失败')
  }
}
</script>

<template>
  <div class="sidebar">
    <div class="sidebar-header">
      <h3>测试用例生成平台</h3>
    </div>

    <!-- 新建按钮 -->
    <div class="sidebar-actions">
      <input
        ref="uploadRef"
        type="file"
        accept=".md,.txt,.docx"
        style="display:none"
        @change="handleFileChange"
      />
      <el-button type="primary" size="small" @click="handleUploadClick" style="width:100%">
        <el-icon><Plus /></el-icon> 新建项目
      </el-button>
    </div>

    <!-- 项目列表 -->
    <div class="project-list">
      <div class="list-header">
        <span>项目列表</span>
        <el-button :icon="Refresh" size="small" text @click="handleRefresh" />
      </div>

      <div v-if="projects.length === 0" class="empty-hint">
        暂无项目，点击上方按钮新建
      </div>

      <div
        v-for="p in projects"
        :key="p.project_id"
        class="project-item"
        :class="{ active: p.project_id === currentId }"
        @click="emit('select', p)"
      >
        <div class="project-name">
          <span
            class="status-dot"
            :style="{ background: statusColors[p.status] || '#c0c4cc' }"
          />
          <span class="name-text">{{ p.name }}</span>
        </div>
        <div class="project-meta">
          <span class="stage-label">{{ stageLabels[p.stage] || p.stage || '待开始' }}</span>
          <span class="status-label">{{ statusLabels[p.status] || p.status || '未知' }}</span>
        </div>
      </div>
    </div>

    <!-- 底部信息 -->
    <div class="sidebar-footer">
      <span>v1.0 · DeepSeek</span>
    </div>
  </div>
</template>

<style scoped>
.sidebar {
  width: 260px;
  min-width: 260px;
  background: #304156;
  color: #bfcbd9;
  display: flex;
  flex-direction: column;
  height: 100vh;
}

.sidebar-header {
  padding: 20px 16px 12px;
  border-bottom: 1px solid rgba(255,255,255,.1);
}

.sidebar-header h3 {
  color: #fff;
  font-size: 16px;
  font-weight: 600;
  white-space: nowrap;
}

.sidebar-actions {
  padding: 12px 16px;
}

.project-list {
  flex: 1;
  overflow-y: auto;
  padding: 0 8px;
}

.list-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 8px 8px 4px;
  font-size: 12px;
  color: #8b9eb0;
}

.empty-hint {
  padding: 24px 16px;
  text-align: center;
  font-size: 13px;
  color: #6b7d8e;
}

.project-item {
  padding: 10px 12px;
  margin: 2px 0;
  border-radius: 6px;
  cursor: pointer;
  transition: background .2s;
}

.project-item:hover {
  background: rgba(255,255,255,.08);
}

.project-item.active {
  background: rgba(64,158,255,.15);
  border-left: 3px solid #409eff;
}

.project-name {
  display: flex;
  align-items: center;
  gap: 8px;
}

.status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}

.name-text {
  color: #e8eaed;
  font-size: 14px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.project-meta {
  display: flex;
  justify-content: space-between;
  margin-top: 4px;
  font-size: 11px;
  color: #8b9eb0;
  padding-left: 16px;
}

.sidebar-footer {
  padding: 12px 16px;
  border-top: 1px solid rgba(255,255,255,.1);
  font-size: 11px;
  color: #6b7d8e;
  text-align: center;
}
</style>
