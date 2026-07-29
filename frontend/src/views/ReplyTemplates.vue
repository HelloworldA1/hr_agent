<template>
  <div class="reply-templates-page">
    <div class="page-layout">
      <!-- 左侧：岗位列表 -->
      <div class="position-list-panel">
        <div class="panel-header">
          <span class="panel-title">选择岗位</span>
        </div>
        <div v-if="positions.length === 0" class="empty-hint">
          <span>暂无岗位</span>
          <router-link to="/positions" class="link">去创建岗位 →</router-link>
        </div>
        <div
          v-for="pos in positions"
          :key="pos.id"
          class="position-item"
          :class="{ active: selectedId === pos.id }"
          @click="selectPosition(pos.id)"
        >
          <div class="position-name">{{ pos.title }}</div>
          <div class="position-badge" v-if="pos.resume_intro_customized">已自定义</div>
          <div class="position-badge default" v-else>默认</div>
        </div>
      </div>

      <!-- 右侧：编辑区 -->
      <div class="editor-panel" v-if="selected">
        <div class="editor-header">
          <h2>{{ selected.title }} — 请求简历话术</h2>
          <div class="editor-actions">
            <el-button
              v-if="selected.resume_intro_customized"
              type="warning"
              plain
              @click="restoreDefault"
              :loading="restoring"
            >
              <el-icon><RefreshLeft /></el-icon>
              恢复默认
            </el-button>
            <el-button type="primary" @click="saveIntro" :loading="saving">
              <el-icon><Check /></el-icon>
              保存
            </el-button>
          </div>
        </div>

        <div class="editor-body">
          <div class="mode-hint" v-if="isCustomMode">
            <el-icon><InfoFilled /></el-icon>
            <span>自定义模式：Agent 会分三段发送。你只需填写"岗位介绍"部分。</span>
          </div>
          <div class="mode-hint default" v-else>
            <el-icon><InfoFilled /></el-icon>
            <span>默认模式：Agent 会发送一条完整话术。编辑内容后保存即可切换到自定义模式。</span>
          </div>

          <div class="editor-form">
            <label class="form-label">{{ isCustomMode ? '岗位介绍（中间段）' : '话术内容' }}</label>
            <el-input
              v-model="introText"
              type="textarea"
              :rows="8"
              :placeholder="isCustomMode ? '请描述你的岗位，例如：\n我们是一家专注 AI 训练的团队...\n工作职责：\n- xxx\n- xxx' : '默认话术，编辑后即变为自定义'"
              maxlength="2000"
              show-word-limit
            />
          </div>

          <!-- 预览区 -->
          <div class="preview-section">
            <div class="preview-header">
              <span class="preview-title">对话预览</span>
              <span class="preview-hint">模拟候选人在 BOSS 中收到的样式</span>
            </div>
            <div class="chat-preview">
              <div class="chat-inner">
                <template v-if="previewIsCustom">
                  <div class="chat-bubble">
                    您好！感谢您对<span class="var">{{ selected.title }}</span>岗位的关注，下面是岗位介绍：
                  </div>
                  <div class="chat-bubble">
                    {{ introText || '（请在上方填写岗位介绍）' }}
                  </div>
                  <div class="chat-bubble">
                    若您对该岗位仍有意向，请向我们发送简历，我们将帮您评估~
                  </div>
                </template>
                <template v-else>
                  <div class="chat-bubble">{{ introText }}</div>
                </template>
              </div>
            </div>
          </div>
        </div>
      </div>

      <!-- 未选中时的占位 -->
      <div class="editor-panel empty" v-else>
        <el-empty description="从左侧选择一个岗位开始编辑话术" />
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Check, RefreshLeft, InfoFilled } from '@element-plus/icons-vue'
import api from '../api'

const positions = ref([])
const selectedId = ref(null)
const introText = ref('')
const originalIntro = ref('')
const originalCustomized = ref(false)
const saving = ref(false)
const restoring = ref(false)

const selected = computed(() =>
  positions.value.find((p) => p.id === selectedId.value) || null
)

// 用户当前"意图"的模式：只要文本被改动过就视为自定义，未动过则跟随 DB 里的状态
const isCustomMode = computed(() => {
  if (!selected.value) return false
  // 若 DB 中标记已自定义 → 一直是自定义
  if (selected.value.resume_intro_customized) return true
  // DB 是默认，但用户改过内容 → 也算自定义
  return introText.value.trim() !== originalIntro.value.trim()
})

// 预览用：跟随 isCustomMode
const previewIsCustom = computed(() => isCustomMode.value)

async function loadPositions() {
  try {
    const { data } = await api.get('/positions')
    positions.value = data.data || []
    if (positions.value.length > 0 && !selectedId.value) {
      selectPosition(positions.value[0].id)
    }
  } catch (e) {
    ElMessage.error('加载岗位列表失败')
    console.error(e)
  }
}

function selectPosition(id) {
  const p = positions.value.find((x) => x.id === id)
  if (!p) return
  selectedId.value = id
  introText.value = p.resume_request_intro || ''
  originalIntro.value = p.resume_request_intro || ''
  originalCustomized.value = !!p.resume_intro_customized
}

async function saveIntro() {
  if (!selected.value) return
  const trimmed = introText.value.trim()
  if (!trimmed) {
    ElMessage.warning('话术内容不能为空')
    return
  }
  saving.value = true
  try {
    // 若内容跟当前默认模板一致（未改动），并且 DB 也不是自定义 → 不用触发切换
    // 只要用户明确保存了内容，就走 PUT 让后端标记为已自定义
    const { data } = await api.put(`/positions/${selected.value.id}`, {
      resume_request_intro: trimmed,
    })
    ElMessage.success('话术已保存')
    // 用 API 返回的最新记录更新本地
    const idx = positions.value.findIndex((p) => p.id === selected.value.id)
    if (idx >= 0 && data.data) {
      positions.value[idx] = data.data
      selectPosition(data.data.id)
    }
  } catch (e) {
    ElMessage.error('保存失败：' + (e.response?.data?.detail || e.message))
  } finally {
    saving.value = false
  }
}

async function restoreDefault() {
  if (!selected.value) return
  try {
    await ElMessageBox.confirm(
      '确认恢复默认话术？当前自定义的岗位介绍将被覆盖。',
      '恢复默认',
      { confirmButtonText: '确认恢复', cancelButtonText: '取消', type: 'warning' }
    )
  } catch {
    return // 用户取消
  }
  restoring.value = true
  try {
    // 后端根据 title 重新生成默认话术
    const defaultText = `您好！感谢您对${selected.value.title}岗位的关注，麻烦您发一份简历（pdf格式），我这边帮您评估一下～`
    const { data } = await api.put(`/positions/${selected.value.id}`, {
      resume_request_intro: defaultText,
      resume_intro_customized: false,
    })
    ElMessage.success('已恢复默认话术')
    const idx = positions.value.findIndex((p) => p.id === selected.value.id)
    if (idx >= 0 && data.data) {
      positions.value[idx] = data.data
      selectPosition(data.data.id)
    }
  } catch (e) {
    ElMessage.error('恢复失败：' + (e.response?.data?.detail || e.message))
  } finally {
    restoring.value = false
  }
}

onMounted(loadPositions)
</script>

<style scoped>
.reply-templates-page {
  padding: 20px;
  height: 100%;
  box-sizing: border-box;
}

.page-layout {
  display: flex;
  gap: 20px;
  height: 100%;
  min-height: 600px;
}

/* 左侧岗位列表 */
.position-list-panel {
  width: 260px;
  flex-shrink: 0;
  background: #fff;
  border-radius: 8px;
  border: 1px solid #E2E8F0;
  overflow-y: auto;
  padding: 12px 0;
}

.panel-header {
  padding: 4px 16px 12px;
  border-bottom: 1px solid #F1F5F9;
}

.panel-title {
  font-size: 14px;
  color: #64748B;
  font-weight: 500;
}

.empty-hint {
  padding: 20px 16px;
  text-align: center;
  color: #94A3B8;
  font-size: 13px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.empty-hint .link {
  color: #2563EB;
  text-decoration: none;
  font-size: 13px;
}

.position-item {
  padding: 10px 16px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  border-left: 3px solid transparent;
  transition: background 0.15s ease;
}

.position-item:hover {
  background: #F8FAFC;
}

.position-item.active {
  background: #EEF2FF;
  border-left-color: #6366F1;
}

.position-name {
  font-size: 14px;
  color: #1E293B;
  font-weight: 500;
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.position-badge {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 10px;
  background: #FEF3C7;
  color: #B45309;
  flex-shrink: 0;
}

.position-badge.default {
  background: #E2E8F0;
  color: #64748B;
}

/* 右侧编辑区 */
.editor-panel {
  flex: 1;
  background: #fff;
  border-radius: 8px;
  border: 1px solid #E2E8F0;
  padding: 24px;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
}

.editor-panel.empty {
  align-items: center;
  justify-content: center;
}

.editor-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 20px;
  padding-bottom: 16px;
  border-bottom: 1px solid #F1F5F9;
}

.editor-header h2 {
  margin: 0;
  font-size: 18px;
  color: #1E293B;
  font-weight: 600;
}

.editor-actions {
  display: flex;
  gap: 12px;
}

.editor-body {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.mode-hint {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  border-radius: 6px;
  background: #FEF3C7;
  color: #92400E;
  font-size: 13px;
}

.mode-hint.default {
  background: #F1F5F9;
  color: #475569;
}

.editor-form {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.form-label {
  font-size: 13px;
  color: #475569;
  font-weight: 500;
}

/* 预览区 */
.preview-section {
  margin-top: 8px;
}

.preview-header {
  display: flex;
  align-items: baseline;
  gap: 12px;
  margin-bottom: 12px;
}

.preview-title {
  font-size: 14px;
  color: #1E293B;
  font-weight: 600;
}

.preview-hint {
  font-size: 12px;
  color: #94A3B8;
}

.chat-preview {
  background: #F0F2F5;
  border-radius: 8px;
  padding: 20px;
  min-height: 240px;
}

.chat-inner {
  display: flex;
  flex-direction: column;
  gap: 12px;
  align-items: flex-end; /* 模拟 Agent 发送方在右侧 */
}

.chat-bubble {
  background: #95EC69; /* 模拟 BOSS/微信绿色气泡 */
  color: #1E293B;
  padding: 10px 14px;
  border-radius: 10px;
  max-width: 70%;
  font-size: 14px;
  line-height: 1.6;
  white-space: pre-wrap;
  word-break: break-word;
  box-shadow: 0 1px 2px rgba(0, 0, 0, 0.05);
}

.chat-bubble .var {
  color: #B45309;
  font-weight: 500;
}
</style>
