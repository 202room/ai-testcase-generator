<script setup>
defineProps({
  stage: { type: String, default: '' },
  message: { type: String, default: '' },
  pct: { type: Number, default: 0 },
  visible: { type: Boolean, default: false },
})

const stageLabels = {
  stage_0_init: '初始化',
  stage_0_5: '模块识别',
  stage_1: '需求解读',
  stage_2: '生成 XMind',
  stage_2_1: '校验 XMind',
  stage_2_5: 'XMind 建议',
  stage_3: '确认 XMind',
  stage_3_5: '交接',
  stage_4: '生成 Excel',
  stage_4_1: '校验 Excel',
  stage_4_5: 'Excel 建议',
  stage_5: '确认',
  stage_6: '学习',
  completed: '完成',
}

import { computed } from 'vue'
const label = computed(() => stageLabels[arguments[0]?.stage] || '')
</script>

<template>
  <div class="progress-bar-wrap" v-if="visible">
    <div class="progress-info">
      <span class="progress-label">{{ message || '准备中...' }}</span>
      <span class="progress-pct">{{ pct }}%</span>
    </div>
    <el-progress :percentage="pct" :stroke-width="6" :show-text="false" />
  </div>
</template>

<style scoped>
.progress-bar-wrap {
  padding: 12px 24px;
  background: #fafafa;
  border-bottom: 1px solid #ebeef5;
}

.progress-info {
  display: flex;
  justify-content: space-between;
  margin-bottom: 6px;
  font-size: 13px;
}

.progress-label {
  color: #606266;
}

.progress-pct {
  color: #409eff;
  font-weight: 600;
}
</style>
