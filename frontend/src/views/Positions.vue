<template>
  <div class="positions-page">
    <!-- 顶部操作栏 -->
    <div class="action-bar">
      <button class="btn-create" @click="openCreate">
        <el-icon><Plus /></el-icon>
        创建岗位
      </button>
    </div>

    <!-- 岗位列表 -->
    <div class="positions-list">
      <div v-if="positions.length === 0" class="empty-state">
        <el-icon :size="48" color="#CBD5E1"><Briefcase /></el-icon>
        <p>暂无岗位</p>
        <span>点击上方按钮创建招聘岗位</span>
      </div>

      <div v-for="pos in positions" :key="pos.id" class="position-card" :class="{ inactive: !pos.is_active }">
        <div class="card-header">
          <div class="card-title-row">
            <h3 class="card-title">{{ pos.title }}</h3>
            <span v-if="!pos.is_active" class="info-tag inactive-tag">已停用</span>
            <div class="card-meta">
              <span v-if="pos.department" class="meta-item">{{ pos.department }}</span>
              <span v-if="pos.department && pos.location" class="meta-sep">|</span>
              <span v-if="pos.location" class="meta-item">{{ pos.location }}</span>
            </div>
          </div>
        </div>

        <div class="card-body">
          <div class="info-row">
            <span v-if="pos.salary_range" class="info-tag salary">{{ pos.salary_range }}</span>
            <span v-if="pos.min_experience != null || pos.max_experience != null" class="info-tag exp">
              {{ formatExp(pos) }}
            </span>
            <span v-if="pos.education_req" class="info-tag edu">{{ pos.education_req }}</span>
            <span class="info-tag" :class="pos.interview_mode === 'online' ? 'mode-online' : 'mode-offline'">
              {{ pos.interview_mode === 'online' ? '线上面试' : '线下面试' }}
            </span>
            <span v-if="pos.auto_schedule_interview" class="info-tag auto-schedule">自动约面</span>
            <span v-if="pos.auto_reject_low_score" class="info-tag auto-reject">自动拒绝C/D</span>
          </div>

          <div v-if="pos.auto_schedule_interview && pos.interview_schedule && pos.interview_schedule.length > 0" class="schedule-row">
            <span class="schedule-label">面试时间:</span>
            <span class="schedule-text">{{ formatSchedule(pos.interview_schedule) }}</span>
          </div>

          <div v-if="pos.required_skills && pos.required_skills.length > 0" class="skills-row">
            <span class="skills-label">必备:</span>
            <span class="skills-text">{{ formatSkills(pos.required_skills) }}</span>
          </div>

          <div v-if="pos.preferred_skills && pos.preferred_skills.length > 0" class="skills-row">
            <span class="skills-label">加分:</span>
            <span class="skills-text">{{ formatSkills(pos.preferred_skills) }}</span>
          </div>

          <div v-if="pos.hr_name" class="hr-row">
            <span class="hr-label">负责HR:</span>
            <span class="hr-name">{{ pos.hr_name }}</span>
          </div>
        </div>

        <div class="card-footer">
          <span class="card-time">{{ formatTime(pos.created_at) }}</span>
          <div class="card-actions">
            <button class="btn-edit" :disabled="!pos.is_active" @click="openEdit(pos)">
              <el-icon :size="13"><Edit /></el-icon>
              编辑
            </button>
            <button v-if="pos.is_active" class="btn-delete" @click="confirmDelete(pos)">
              <el-icon :size="13"><Delete /></el-icon>
              删除
            </button>
            <button v-else class="btn-restore" @click="doRestore(pos)">
              <el-icon :size="13"><RefreshRight /></el-icon>
              恢复
            </button>
          </div>
        </div>
      </div>
    </div>

    <!-- 创建/编辑弹窗 -->
    <PositionFormDialog
      v-model:visible="showFormDialog"
      :position="editingPosition"
      @submitted="onFormSubmitted"
    />

    <!-- 删除确认弹窗 -->
    <el-dialog
      v-model="showDeleteDialog"
      title="确认删除岗位"
      width="360px"
      :close-on-click-modal="false"
    >
      <p class="confirm-text">
        确定要删除岗位 <strong>{{ deletingPosition?.title }}</strong> 吗？<br/>
        <span class="confirm-sub">删除后该岗位将不再参与候选人匹配。</span>
      </p>
      <template #footer>
        <div class="dialog-footer">
          <button class="btn-cancel" @click="showDeleteDialog = false">取消</button>
          <button class="btn-danger" @click="doDelete">确认删除</button>
        </div>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import api from '../api/index.js'
import PositionFormDialog from '../components/PositionFormDialog.vue'

const positions = ref([])
const showFormDialog = ref(false)
const editingPosition = ref(null)
const showDeleteDialog = ref(false)
const deletingPosition = ref(null)

async function fetchPositions() {
  try {
    const res = await api.get('/positions')
    positions.value = res.data.data
  } catch (e) {
    console.error('获取岗位列表失败', e)
  }
}

onMounted(() => {
  fetchPositions()
})

function openCreate() {
  editingPosition.value = null
  showFormDialog.value = true
}

function openEdit(pos) {
  editingPosition.value = pos
  showFormDialog.value = true
}

async function onFormSubmitted(formData) {
  try {
    if (formData.id) {
      const { id, ...data } = formData
      await api.put(`/positions/${id}`, data)
    } else {
      await api.post('/positions', formData)
    }
    await fetchPositions()
  } catch (e) {
    console.error('保存岗位失败', e)
  }
}

function confirmDelete(pos) {
  deletingPosition.value = pos
  showDeleteDialog.value = true
}

async function doDelete() {
  if (!deletingPosition.value) return
  try {
    await api.delete(`/positions/${deletingPosition.value.id}`)
    await fetchPositions()
  } catch (e) {
    console.error('删除岗位失败', e)
  }
  showDeleteDialog.value = false
  deletingPosition.value = null
}

async function doRestore(pos) {
  try {
    await api.put(`/positions/${pos.id}/restore`)
    await fetchPositions()
  } catch (e) {
    console.error('恢复岗位失败', e)
  }
}

function formatExp(pos) {
  if (pos.min_experience != null && pos.max_experience != null) {
    return `${pos.min_experience}-${pos.max_experience}年`
  }
  if (pos.min_experience != null) return `${pos.min_experience}年+`
  if (pos.max_experience != null) return `${pos.max_experience}年以内`
  return ''
}

function formatSkills(skills) {
  if (Array.isArray(skills)) return skills.join('、')
  return skills || ''
}

function formatTime(time) {
  if (!time) return ''
  return new Date(time).toLocaleString('zh-CN', {
    year: 'numeric', month: '2-digit', day: '2-digit'
  })
}

const dayNames = ['', '周一', '周二', '周三', '周四', '周五', '周六', '周日']

function formatSchedule(schedule) {
  if (!Array.isArray(schedule)) return ''
  return schedule.map(s => `${dayNames[s.day_of_week] || ''} ${s.start_time}-${s.end_time}`).join('、')
}
</script>

<style scoped>
.positions-page {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.action-bar {
  display: flex;
  align-items: center;
}

.btn-create {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 18px;
  border: none;
  background: var(--primary);
  color: #fff;
  border-radius: 8px;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s ease;
}

.btn-create:hover {
  background: #1D4ED8;
}

.positions-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 80px 20px;
  gap: 8px;
  background: #fff;
  border: 1px solid var(--border);
  border-radius: var(--radius);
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

.position-card {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  padding: 20px;
  transition: box-shadow 0.15s ease;
}

.position-card:hover {
  box-shadow: var(--shadow-md);
}

.position-card.inactive {
  opacity: 0.55;
  background: #F8FAFC;
}

.position-card.inactive:hover {
  box-shadow: none;
}

.inactive-tag {
  background: #E2E8F0;
  color: #64748B;
}

.card-header {
  margin-bottom: 12px;
}

.card-title-row {
  display: flex;
  align-items: baseline;
  gap: 12px;
  flex-wrap: wrap;
}

.card-title {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
  color: var(--text-primary);
}

.card-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  color: var(--text-muted);
}

.meta-sep {
  color: var(--border);
}

.card-body {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.info-row {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.info-tag {
  padding: 3px 10px;
  border-radius: 5px;
  font-size: 12px;
  font-weight: 500;
}

.info-tag.salary {
  background: #FEF3C7;
  color: #B45309;
}

.info-tag.exp {
  background: #EFF6FF;
  color: #2563EB;
}

.info-tag.edu {
  background: #F0FDF4;
  color: #16A34A;
}

.info-tag.auto-schedule {
  background: #EDE9FE;
  color: #7C3AED;
}

.info-tag.auto-reject {
  background: #FEF2F2;
  color: #DC2626;
}

.info-tag.mode-offline {
  background: #CCFBF1;
  color: #0F766E;
}

.info-tag.mode-online {
  background: #E0F2FE;
  color: #0369A1;
}

.schedule-row {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
}

.schedule-label {
  color: var(--text-muted);
  flex-shrink: 0;
}

.schedule-text {
  color: var(--text-secondary);
}

.skills-row {
  display: flex;
  align-items: center;
  gap: 6px;
}

.skills-label {
  font-size: 12px;
  color: var(--text-muted);
  flex-shrink: 0;
}

.skills-text {
  font-size: 12px;
  color: var(--text-secondary);
}

.hr-row {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
}

.hr-label {
  color: var(--text-muted);
}

.hr-name {
  color: var(--text-secondary);
  font-weight: 500;
}

.card-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid #F1F5F9;
}

.card-time {
  font-size: 12px;
  color: var(--text-muted);
}

.card-actions {
  display: flex;
  gap: 6px;
}

.btn-edit, .btn-delete {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 5px 12px;
  border: 1px solid var(--border);
  background: #fff;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s ease;
}

.btn-edit {
  color: var(--text-secondary);
}

.btn-edit:hover {
  border-color: var(--primary);
  color: var(--primary);
}

.btn-delete {
  color: var(--text-muted);
}

.btn-delete:hover {
  border-color: #DC2626;
  color: #DC2626;
  background: #FEF2F2;
}

.btn-restore {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 5px 12px;
  border: 1px solid #10B981;
  background: #fff;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 500;
  color: #10B981;
  cursor: pointer;
  transition: all 0.15s ease;
}

.btn-restore:hover {
  background: #ECFDF5;
  border-color: #059669;
  color: #059669;
}

.btn-edit:disabled {
  opacity: 0.4;
  cursor: not-allowed;
  pointer-events: none;
}

/* 确认弹窗 */
.confirm-text {
  margin: 0;
  font-size: 13px;
  line-height: 1.8;
  color: var(--text-primary);
}

.confirm-sub {
  font-size: 12px;
  color: var(--text-muted);
}

.dialog-footer {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}

.btn-cancel {
  padding: 6px 16px;
  border: 1px solid var(--border);
  background: #fff;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 500;
  color: var(--text-secondary);
  cursor: pointer;
  transition: all 0.15s ease;
}

.btn-cancel:hover {
  background: var(--bg);
}

.btn-danger {
  padding: 6px 16px;
  border: none;
  background: #DC2626;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 500;
  color: #fff;
  cursor: pointer;
  transition: all 0.15s ease;
}

.btn-danger:hover {
  background: #B91C1C;
}
</style>
