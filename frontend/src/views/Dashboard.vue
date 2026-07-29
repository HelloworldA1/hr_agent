<template>
  <div class="dashboard">
    <!-- Agent 控制面板 -->
    <div class="control-panel">
      <div class="control-header">
        <span class="control-title">Agent 控制</span>
      </div>
      <div class="control-body">
        <div class="status-row">
          <div class="status-item">
            <span class="status-dot" :class="agentStatusClass"></span>
            <span class="status-label">Agent:</span>
            <span class="status-text">{{ agentStatusText }}</span>
          </div>
          <div class="status-item">
            <span class="status-dot" :class="recommendEnabled ? 'dot-green' : 'dot-orange'"></span>
            <span class="status-label">推荐打招呼:</span>
            <span class="status-text">{{ recommendEnabled ? '开启' : '需升级 VIP' }}</span>
            <button v-if="!recommendEnabled" class="btn-vip" @click="enableRecommend">已升级 VIP</button>
          </div>
        </div>
        <div class="control-buttons">
          <button
            class="btn-control btn-start"
            @click="handleStartAgent"
            :disabled="agentStatus === 'running'"
          >
            <el-icon><VideoPlay /></el-icon>
            启动 Agent
          </button>
          <button
            class="btn-control btn-stop"
            @click="stopAgent"
            :disabled="agentStatus !== 'running'"
          >
            <el-icon><VideoPause /></el-icon>
            停止 Agent
          </button>
        </div>
        <div class="check-info" v-if="agentStatus === 'running' && nextCheckText !== '--'">
          <span class="check-label">下次检测:</span>
          <span class="check-value">{{ nextCheckText }}</span>
        </div>
      </div>
    </div>

    <!-- 统计卡片 -->
    <div class="stats-grid">
      <div class="stat-card">
        <div class="stat-icon" style="background: #EFF6FF; color: #2563EB;">
          <el-icon :size="22"><ChatDotRound /></el-icon>
        </div>
        <div class="stat-content">
          <div class="stat-value">{{ stats.newToday }}</div>
          <div class="stat-label">今日新消息</div>
        </div>
      </div>

      <div class="stat-card">
        <div class="stat-icon" style="background: #FEF3C7; color: #D97706;">
          <el-icon :size="22"><Clock /></el-icon>
        </div>
        <div class="stat-content">
          <div class="stat-value">{{ stats.pendingApproval }}</div>
          <div class="stat-label">待审批</div>
        </div>
      </div>

      <div class="stat-card">
        <div class="stat-icon" style="background: #F0FDF4; color: #16A34A;">
          <el-icon :size="22"><Check /></el-icon>
        </div>
        <div class="stat-content">
          <div class="stat-value">{{ stats.interviewed }}</div>
          <div class="stat-label">已约面</div>
        </div>
      </div>

      <div class="stat-card">
        <div class="stat-icon" style="background: #EDE9FE; color: #7C3AED;">
          <el-icon :size="22"><Loading /></el-icon>
        </div>
        <div class="stat-content">
          <div class="stat-value">{{ stats.inProgress }}</div>
          <div class="stat-label">进行中</div>
        </div>
      </div>
    </div>

    <!-- 日志 + 异常 并排 -->
    <div class="log-grid">
      <!-- Agent 日志 -->
      <div class="log-card">
        <div class="log-header">
          <span class="log-title">Agent 实时日志</span>
          <div class="log-actions">
            <el-tag size="small" type="success" effect="plain" round>实时</el-tag>
            <button class="btn-clear" @click="handleClearLogs" v-if="logsStore.logs.length > 0">
              清除日志
            </button>
          </div>
        </div>
        <div class="log-body" ref="logBodyRef">
          <div v-for="(log, index) in logsStore.logs" :key="index" class="log-line">
            <span class="log-time">{{ formatTime(log.time) }}</span>
            <span class="log-level" :class="'level-' + log.level">{{ log.level }}</span>
            <span class="log-msg">{{ log.message }}</span>
          </div>
          <div v-if="logsStore.logs.length === 0" class="log-empty">
            等待 Agent 启动...
          </div>
        </div>
      </div>

      <!-- 异常面板 -->
      <div class="log-card error-panel">
        <div class="log-header error-header">
          <span class="log-title">异常信息</span>
          <span class="error-badge" v-if="errorLogs.length > 0">{{ errorLogs.length }}</span>
        </div>
        <div class="log-body error-body" ref="errorBodyRef">
          <div v-for="(log, index) in errorLogs" :key="index" class="log-line">
            <span class="log-time">{{ formatTime(log.time) }}</span>
            <span class="log-msg error-msg">{{ log.message }}</span>
          </div>
          <div v-if="errorLogs.length === 0" class="log-empty">
            暂无异常
          </div>
        </div>
      </div>
    </div>
    <!-- 卡住自查弹窗 -->
    <el-dialog
      v-model="showStuckDialog"
      title="Agent 已强制停止"
      width="460px"
      :close-on-click-modal="false"
    >
      <div class="stuck-dialog-body">
        <p>Agent 超过 10 分钟没有响应，已被强制停止。</p>
        <p><strong>请检查以下事项后再启动：</strong></p>
        <ol>
          <li>确认 BOSS 直聘客户端窗口正常打开</li>
          <li>确认没有弹窗遮挡（安全验证、系统更新等）</li>
          <li>将 BOSS 直聘切换回「消息」页面的「未读」列表</li>
        </ol>
        <p class="stuck-dialog-hint">确认以上状态正常后，点击下方关闭弹窗，再手动启动 Agent。</p>
      </div>
      <template #footer>
        <button class="btn-control btn-start" @click="dismissStuckDialog">我已检查，关闭</button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, watch, nextTick } from 'vue'
import api from '../api/index.js'
import { useLogsStore } from '../stores/logs.js'

const logsStore = useLogsStore()

const stats = ref({
  newToday: 0,
  pendingApproval: 0,
  interviewed: 0,
  inProgress: 0
})

const agentStatus = ref('stopped')
const nextCheckTime = ref(null)
const showStuckDialog = ref(false)
const recommendEnabled = ref(true)
const logBodyRef = ref(null)
const errorBodyRef = ref(null)
let statusTimer = null

const errorLogs = computed(() => {
  return logsStore.logs.filter(l => l.level === 'error')
})

const agentStatusClass = computed(() => ({
  'dot-green': agentStatus.value === 'running',
  'dot-red': agentStatus.value === 'stopped'
}))

const agentStatusText = computed(() => {
  return agentStatus.value === 'running' ? '运行中' : '已停止'
})

const nextCheckText = computed(() => {
  if (!nextCheckTime.value) return '--'
  const next = new Date(nextCheckTime.value)
  const now = new Date()
  const diffMin = Math.max(0, Math.round((next - now) / 60000))
  const timeStr = next.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
  return `${timeStr} (${diffMin} 分钟后)`
})

function formatTime(isoStr) {
  if (!isoStr) return ''
  const d = new Date(isoStr)
  return d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
}

async function fetchStatus() {
  try {
    const res = await api.get('/agent/status')
    agentStatus.value = res.data.agent || 'stopped'
    nextCheckTime.value = res.data.next_check || null
    if (res.data.force_stopped && !showStuckDialog.value) {
      showStuckDialog.value = true
    }
  } catch {
    // API 未启动时保持默认
  }
}

async function fetchRecommendStatus() {
  try {
    const res = await api.get('/settings/recommend_enabled')
    recommendEnabled.value = res.data.recommend_enabled
  } catch {
    // ignore
  }
}

async function enableRecommend() {
  try {
    await api.put('/settings/recommend_enabled', { enabled: true })
    recommendEnabled.value = true
  } catch {
    // ignore
  }
}

async function fetchStats() {
  try {
    const res = await api.get('/stats')
    stats.value = res.data
  } catch {
    // 后端未启动时保持 0
  }
}

function handleVisibilityChange() {
  if (document.visibilityState === 'visible') {
    fetchStats()
    fetchStatus()
    fetchRecommendStatus()
  }
}

async function handleStartAgent() {
  try {
    const res = await api.post('/agent/start')
    if (res.data.status === 'already_running') {
      return
    }
    agentStatus.value = 'running'
  } catch (e) {
    const detail = e.response?.data?.detail || e.message
    logsStore.logs.push({
      time: new Date().toISOString(),
      level: 'error',
      message: `启动失败: ${detail}`
    })
  }
}

async function stopAgent() {
  try {
    await api.post('/agent/stop')
    agentStatus.value = 'stopped'
    nextCheckTime.value = null
    possiblyStuck.value = false
  } catch {
    // ignore
  }
}

async function dismissStuckDialog() {
  showStuckDialog.value = false
  try {
    await api.post('/agent/clear-force-stopped')
  } catch {
    // ignore
  }
}

async function handleClearLogs() {
  await logsStore.clearLogs()
}

function scrollToBottom() {
  nextTick(() => {
    if (logBodyRef.value) {
      logBodyRef.value.scrollTop = logBodyRef.value.scrollHeight
    }
    if (errorBodyRef.value) {
      errorBodyRef.value.scrollTop = errorBodyRef.value.scrollHeight
    }
  })
}

watch(() => logsStore.logs.length, scrollToBottom)

onMounted(async () => {
  logsStore.connectWs()
  await logsStore.loadHistory()
  fetchStats()
  fetchStatus()
  fetchRecommendStatus()
  statusTimer = setInterval(() => { fetchStatus(); fetchRecommendStatus() }, 10000)
  document.addEventListener('visibilitychange', handleVisibilityChange)
  scrollToBottom()
})

onUnmounted(() => {
  if (statusTimer) clearInterval(statusTimer)
  document.removeEventListener('visibilitychange', handleVisibilityChange)
  logsStore.disconnectWs()
})
</script>

<style scoped>
.dashboard {
  display: flex;
  flex-direction: column;
  gap: 24px;
}

/* Agent 控制面板 */
.control-panel {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  overflow: hidden;
}

.control-header {
  padding: 16px 20px;
  border-bottom: 1px solid var(--border);
}

.control-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-secondary);
}

.control-body {
  padding: 20px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.status-row {
  display: flex;
  gap: 32px;
}

.status-item {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
}

.status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}

.dot-green {
  background: #16A34A;
  box-shadow: 0 0 6px rgba(22, 163, 74, 0.4);
}

.dot-red {
  background: #DC2626;
  box-shadow: 0 0 6px rgba(220, 38, 38, 0.3);
}

.dot-orange {
  background: #D97706;
  box-shadow: 0 0 6px rgba(217, 119, 6, 0.3);
}

.status-label {
  color: var(--text-muted);
  font-weight: 500;
}

.status-text {
  color: var(--text-primary);
  font-weight: 600;
}

.stuck-dialog-body {
  font-size: 14px;
  line-height: 1.8;
  color: #374151;
}

.stuck-dialog-body ol {
  padding-left: 20px;
  margin: 12px 0;
}

.stuck-dialog-body li {
  margin: 4px 0;
}

.stuck-dialog-hint {
  margin-top: 12px;
  color: #6B7280;
  font-size: 13px;
}

.btn-vip {
  margin-left: 8px;
  padding: 3px 10px;
  border: 1px solid #D97706;
  background: #FEF3C7;
  border-radius: 6px;
  font-size: 11px;
  font-weight: 500;
  color: #D97706;
  cursor: pointer;
  transition: all 0.15s ease;
}

.btn-vip:hover {
  background: #D97706;
  color: #fff;
}

.control-buttons {
  display: flex;
  gap: 10px;
}

.btn-control {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 9px 18px;
  border: none;
  border-radius: 8px;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s ease;
}

.btn-control:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.btn-start {
  background: #F0FDF4;
  color: #16A34A;
}

.btn-start:hover:not(:disabled) {
  background: #DCFCE7;
}

.btn-stop {
  background: #FEF2F2;
  color: #DC2626;
}

.btn-stop:hover:not(:disabled) {
  background: #FEE2E2;
}

.check-info {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  padding: 8px 12px;
  background: #F8FAFC;
  border-radius: 6px;
}

.check-label {
  color: var(--text-muted);
}

.check-value {
  color: var(--text-secondary);
  font-weight: 500;
}

/* 统计卡片 */
.stats-grid {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 16px;
}

.stat-card {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 20px;
  display: flex;
  align-items: center;
  gap: 16px;
  transition: box-shadow 0.2s ease;
}

.stat-card:hover {
  box-shadow: var(--shadow-md);
}

.stat-icon {
  width: 48px;
  height: 48px;
  border-radius: 12px;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}

.stat-content {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.stat-value {
  font-size: 28px;
  font-weight: 700;
  color: var(--text-primary);
  line-height: 1.2;
}

.stat-label {
  font-size: 13px;
  color: var(--text-muted);
}

/* 日志 + 异常并排 */
.log-grid {
  display: grid;
  grid-template-columns: 3fr 2fr;
  gap: 16px;
}

/* 日志区 */
.log-card {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  overflow: hidden;
}

.log-header {
  padding: 16px 20px;
  border-bottom: 1px solid var(--border);
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.log-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-secondary);
}

.log-actions {
  display: flex;
  align-items: center;
  gap: 10px;
}

.btn-clear {
  padding: 4px 10px;
  border: 1px solid #E5E7EB;
  border-radius: 6px;
  background: #fff;
  font-size: 12px;
  color: #6B7280;
  cursor: pointer;
  transition: all 0.15s ease;
}

.btn-clear:hover {
  background: #F9FAFB;
  border-color: #D1D5DB;
  color: #374151;
}

.log-body {
  height: 360px;
  overflow-y: auto;
  padding: 16px 20px;
  background: #FAFBFC;
  font-family: 'SF Mono', 'JetBrains Mono', 'Fira Code', monospace;
  font-size: 12.5px;
  line-height: 2;
}

.log-line {
  display: flex;
  align-items: center;
  gap: 12px;
}

.log-time {
  color: var(--text-muted);
  flex-shrink: 0;
  font-size: 11px;
}

.log-level {
  padding: 1px 6px;
  border-radius: 4px;
  font-size: 10px;
  font-weight: 600;
  text-transform: uppercase;
  flex-shrink: 0;
}

.level-info {
  background: #EFF6FF;
  color: #2563EB;
}

.level-warn {
  background: #FEF3C7;
  color: #D97706;
}

.level-error {
  background: #FEF2F2;
  color: #DC2626;
}

.log-msg {
  color: var(--text-primary);
}

.log-empty {
  color: var(--text-muted);
  text-align: center;
  padding: 40px 0;
  font-family: inherit;
}

/* 异常面板 */
.error-panel {
  border-color: #FECACA;
}

.error-header {
  background: #FEF2F2;
}

.error-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 20px;
  height: 20px;
  padding: 0 6px;
  border-radius: 10px;
  background: #DC2626;
  color: #fff;
  font-size: 11px;
  font-weight: 700;
  margin-left: 8px;
}

.error-body {
  background: #FFFBFB;
}

.error-msg {
  color: #991B1B;
}
</style>
