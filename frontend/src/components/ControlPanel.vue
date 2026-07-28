<script setup>
import { getDownloadUrl } from '../api.js'

const props = defineProps({
  projectId: { type: String, default: '' },
  projectName: { type: String, default: '' },
  isGenerating: { type: Boolean, default: false },
  acceptSuggestions: { type: Boolean, default: true },
  hasXmind: { type: Boolean, default: false },
  hasExcel: { type: Boolean, default: false },
})

const emit = defineEmits([
  'update:acceptSuggestions',
  'start',
  'cancel',
])

function downloadXmind() {
  if (props.projectId) {
    window.open(getDownloadUrl(props.projectId, 'xmind'), '_blank')
  }
}

function downloadExcel() {
  if (props.projectId) {
    window.open(getDownloadUrl(props.projectId, 'excel'), '_blank')
  }
}
</script>

<template>
  <div class="control-panel">
    <!-- 当前项目名 -->
    <div class="project-info">
      <span v-if="projectName" class="project-name">{{ projectName }}</span>
      <span v-else class="project-name-placeholder">请先新建或选择一个项目</span>
    </div>

    <div class="control-actions">
      <!-- 一键采纳开关 -->
      <div class="switch-wrap">
        <span class="switch-label">一键采纳建议</span>
        <el-switch
          :model-value="acceptSuggestions"
          @update:model-value="val => emit('update:acceptSuggestions', val)"
          :disabled="isGenerating"
          size="small"
        />
      </div>

      <!-- 生成 / 取消按钮 -->
      <el-button
        v-if="!isGenerating"
        type="primary"
        @click="emit('start')"
        :disabled="!projectId"
        size="large"
      >
        🚀 开始生成
      </el-button>
      <el-button v-else type="danger" @click="emit('cancel')" size="large">
        ⏹ 取消生成
      </el-button>

      <!-- 分隔 -->
      <el-divider direction="vertical" />

      <!-- 下载按钮 -->
      <el-button
        :type="hasXmind ? 'success' : 'info'"
        :disabled="!hasXmind"
        @click="downloadXmind"
      >
        📥 下载 XMind
      </el-button>
      <el-button
        :type="hasExcel ? 'success' : 'info'"
        :disabled="!hasExcel"
        @click="downloadExcel"
      >
        📥 下载 Excel
      </el-button>
    </div>
  </div>
</template>

<style scoped>
.control-panel {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 14px 24px;
  border-top: 1px solid #ebeef5;
  background: #fafafa;
  gap: 12px;
}

.project-info {
  flex-shrink: 0;
}

.project-name {
  font-size: 15px;
  font-weight: 600;
  color: #303133;
}

.project-name-placeholder {
  font-size: 13px;
  color: #a8abb2;
}

.control-actions {
  display: flex;
  align-items: center;
  gap: 14px;
}

.switch-wrap {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: #909399;
}
</style>
