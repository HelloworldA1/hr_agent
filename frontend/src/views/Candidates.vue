<template>
  <div class="candidates-page">
    <!-- 状态筛选标签 -->
    <div class="filter-bar">
      <div class="filter-tabs">
        <button
          v-for="tab in tabs"
          :key="tab.key"
          class="filter-tab"
          :class="{ active: activeTab === tab.key }"
          @click="activeTab = tab.key"
        >
          {{ tab.label }}
          <span v-if="tab.count > 0" class="tab-count">{{ tab.count }}</span>
        </button>
      </div>
      <input
        v-model="searchQuery"
        class="search-input"
        placeholder="搜索姓名、电话、岗位..."
      />
    </div>

    <!-- 候选人列表 -->
    <div class="candidates-list">
      <div v-if="candidates.length === 0" class="empty-state">
        <el-icon :size="48" color="#CBD5E1"><User /></el-icon>
        <p>暂无候选人数据</p>
        <span>Agent 检测到新消息后将自动添加</span>
      </div>

      <div v-else class="candidate-table-wrap">
        <table class="candidate-table">
          <thead>
            <tr>
              <th>候选人</th>
              <th>岗位</th>
              <th>电话</th>
              <th>状态</th>
              <th>评分</th>
              <th>面试时间</th>
              <th>简历</th>
              <th>报告</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="c in candidates" :key="c.id">
              <td>
                <div class="cell-name">
                  <div class="avatar">{{ (c.boss_chat_name || '?')[0] }}</div>
                  <span>{{ c.boss_chat_name }}</span>
                </div>
              </td>
              <td><span class="cell-position">{{ c.position_name || '-' }}</span></td>
              <td><span class="cell-phone">{{ c.phone || '-' }}</span></td>
              <td><span class="status-badge" :class="'status-' + getStatusColor(c.status)">{{ getStatusLabel(c.status) }}</span></td>
              <td>
                <span v-if="c.match_score" class="cell-score">{{ c.match_score }}</span>
                <span v-else class="cell-empty">-</span>
              </td>
              <td><span class="cell-time">{{ formatInterview(c) }}</span></td>
              <td>
                <a v-if="c.resume_path" class="btn-resume" :href="'/api/resumes/' + c.id" target="_blank" @click.stop>简历</a>
                <span v-else class="cell-empty">-</span>
              </td>
              <td>
                <a v-if="c.match_report_path" class="btn-report" :href="'/api/reports/' + c.id" target="_blank" @click.stop>报告</a>
                <span v-else class="cell-empty">-</span>
              </td>
              <td>
                <button
                  class="btn-intervene"
                  :disabled="isTerminal(c.status) || c.status === 'pending_approval'"
                  @click="handleIntervene(c)"
                >{{ c.status === 'pending_approval' ? '人工介入中' : '人工介入' }}</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import { useRouter } from 'vue-router'
import api from '../api/index.js'

const router = useRouter()
const activeTab = ref('all')
const searchQuery = ref('')
const allCandidates = ref([])

const candidates = computed(() => {
  if (!searchQuery.value.trim()) return allCandidates.value
  const q = searchQuery.value.trim().toLowerCase()
  return allCandidates.value.filter(c =>
    (c.boss_chat_name || '').toLowerCase().includes(q) ||
    (c.phone || '').includes(q) ||
    (c.position_name || '').toLowerCase().includes(q)
  )
})

const tabs = ref([
  { key: 'all', label: '全部', count: 0 },
  { key: 'pending_approval', label: '待审批', count: 0 },
  { key: 'in_progress', label: '进行中', count: 0 },
  { key: 'completed', label: '已完成', count: 0 }
])

const fetchCandidates = async () => {
  try {
    const res = await api.get('/candidates', { params: { status: activeTab.value } })
    allCandidates.value = res.data.data
    const counts = res.data.counts
    tabs.value[0].count = counts.all
    tabs.value[1].count = counts.pending_approval
    tabs.value[2].count = counts.in_progress
    tabs.value[3].count = counts.completed
  } catch (e) {
    console.error('获取候选人列表失败', e)
  }
}

onMounted(fetchCandidates)
watch(activeTab, fetchCandidates)

const goDetail = (id) => {
  router.push(`/candidates/${id}`)
}

const handleIntervene = async (c) => {
  try {
    await api.put(`/candidates/${c.id}/status`, { status: 'pending_approval' })
    c.status = 'pending_approval'
  } catch (e) {
    console.error('人工介入失败', e)
  }
}

const isTerminal = (status) => {
  const terminals = ['rejected', 'archived', 'invalid', 'interview_confirmed', 'interview_scheduled', 'interview_card_sent']
  return terminals.includes(status)
}

const getStatusColor = (status) => {
  const map = {
    resume_unrequest: 'info',
    pending_approval: 'warning',
    approved: 'success',
    interview_scheduled: 'success',
    interview_card_sent: 'success',
    interview_confirmed: 'success',
    scheduling_interview: 'warning',
    rejected: 'danger',
    archived: 'muted',
    error: 'danger',
    invalid: 'muted',
    waiting_for_resume: 'info'
  }
  return map[status] || 'info'
}

const getStatusLabel = (status) => {
  const map = {
    resume_unrequest: '未索要简历',
    new_message_detected: '新消息',
    opened: '已打开',
    position_matched: '已匹配',
    resume_requested: '已索要简历',
    waiting_for_resume: '等待简历',
    resume_detected: '检测到简历',
    resume_downloaded: '已下载',
    parsed_and_scored: '已评分',
    pending_approval: '待审批',
    approved: '已通过',
    rejected: '已拒绝',
    interview_scheduled: '已约面',
    interview_card_sent: '面试卡片已发送',
    interview_confirmed: '面试已确认',
    scheduling_interview: '敲定时间中',
    archived: '已归档',
    invalid: '无效',
    no_match: '无匹配',
    error: '异常'
  }
  return map[status] || status
}

const formatInterview = (c) => {
  if (!c.interview_date) return '暂无面试'
  return `${c.interview_date} ${c.interview_start_time}-${c.interview_end_time}`
}
</script>

<style scoped>
.candidates-page {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.filter-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}

.search-input {
  padding: 8px 14px;
  border: 1px solid var(--border);
  border-radius: 8px;
  font-size: 13px;
  width: 220px;
  outline: none;
  transition: border-color 0.15s ease;
}

.search-input:focus {
  border-color: var(--primary);
  box-shadow: 0 0 0 2px rgba(37, 99, 235, 0.1);
}

.search-input::placeholder {
  color: var(--text-muted);
}

.filter-tabs {
  display: flex;
  gap: 4px;
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 4px;
}

.filter-tab {
  padding: 8px 16px;
  border: none;
  background: transparent;
  border-radius: 7px;
  font-size: 13px;
  font-weight: 500;
  color: var(--text-secondary);
  cursor: pointer;
  transition: all 0.15s ease;
  display: flex;
  align-items: center;
  gap: 6px;
}

.filter-tab:hover {
  background: var(--bg);
}

.filter-tab.active {
  background: var(--primary);
  color: #fff;
}

.tab-count {
  background: rgba(255,255,255,0.25);
  padding: 1px 6px;
  border-radius: 10px;
  font-size: 11px;
}

.filter-tab:not(.active) .tab-count {
  background: var(--bg);
  color: var(--text-muted);
}

.candidates-list {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  overflow: hidden;
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 80px 20px;
  gap: 8px;
}

.empty-state p {
  margin: 0;
  font-size: 15px;
  font-weight: 500;
  color: var(--text-secondary);
}

.empty-state span {
  font-size: 13px;
  color: var(--text-muted);
}

.candidate-table-wrap {
  overflow-x: auto;
}

.candidate-table {
  width: 100%;
  min-width: 900px;
  border-collapse: collapse;
}

.candidate-table thead tr {
  border-bottom: 1px solid var(--border);
}

.candidate-table th {
  padding: 12px 10px;
  text-align: left;
  font-size: 11px;
  font-weight: 600;
  color: var(--text-muted);
  text-transform: uppercase;
  letter-spacing: 0.5px;
  background: var(--bg);
  white-space: nowrap;
}

.candidate-table tbody tr {
  border-bottom: 1px solid #F1F5F9;
  transition: background 0.1s ease;
}

.candidate-table tbody tr:hover {
  background: #F8FAFC;
}

.candidate-table td {
  padding: 14px 10px;
  font-size: 13.5px;
  white-space: nowrap;
}

.cell-name {
  display: flex;
  align-items: center;
  gap: 10px;
  font-weight: 500;
}

.avatar {
  width: 32px;
  height: 32px;
  border-radius: 8px;
  background: linear-gradient(135deg, #2563EB, #7C3AED);
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 13px;
  font-weight: 600;
}

.cell-position {
  color: var(--text-secondary);
  font-size: 13px;
}

.cell-phone {
  color: var(--text-secondary);
  font-size: 13px;
}

.status-badge {
  padding: 3px 10px;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 500;
}

.status-info { background: #EFF6FF; color: #2563EB; }
.status-warning { background: #FEF3C7; color: #D97706; }
.status-success { background: #F0FDF4; color: #16A34A; }
.status-danger { background: #FEF2F2; color: #DC2626; }
.status-muted { background: #F1F5F9; color: #64748B; }

.cell-score {
  font-weight: 600;
  color: var(--primary);
}

.cell-empty {
  color: var(--text-muted);
}

.cell-time {
  color: var(--text-muted);
  font-size: 12.5px;
}

.btn-resume {
  padding: 5px 12px;
  border: 1px solid #2563EB;
  background: #EFF6FF;
  border-radius: 6px;
  font-size: 12px;
  color: #2563EB;
  text-decoration: none;
  cursor: pointer;
  transition: all 0.15s ease;
}

.btn-resume:hover {
  background: #2563EB;
  color: #fff;
}

.btn-report {
  padding: 5px 12px;
  border: 1px solid #16A34A;
  background: #F0FDF4;
  border-radius: 6px;
  font-size: 12px;
  color: #16A34A;
  text-decoration: none;
  cursor: pointer;
  transition: all 0.15s ease;
}

.btn-report:hover {
  background: #16A34A;
  color: #fff;
}

.btn-intervene {
  padding: 5px 12px;
  border: 1px solid #D97706;
  background: #FEF3C7;
  border-radius: 6px;
  font-size: 12px;
  color: #D97706;
  cursor: pointer;
  transition: all 0.15s ease;
}

.btn-intervene:hover:not(:disabled) {
  background: #D97706;
  color: #fff;
}

.btn-intervene:disabled {
  border-color: #E5E7EB;
  background: #F1F5F9;
  color: #94A3B8;
  cursor: not-allowed;
}
</style>
