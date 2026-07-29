<template>
  <div class="calendar-page">
    <!-- 左侧面试官面板 -->
    <div class="interviewer-panel" :class="{ collapsed: panelCollapsed }">
      <div class="panel-content" v-show="!panelCollapsed">
        <div class="panel-header">
          <span class="panel-title">面试官一览</span>
        </div>

        <button class="btn-add-interviewer" @click="showAddDialog = true">
          <el-icon><Plus /></el-icon>
          添加面试官
        </button>

        <div class="interviewer-list">
          <div
            v-for="interviewer in interviewers"
            :key="interviewer.id"
            class="interviewer-card"
            :class="{ active: selectedInterviewer === interviewer.id }"
            @click="selectInterviewer(interviewer.id)"
          >
            <div class="interviewer-avatar" :style="{ background: interviewer.color }">
              {{ interviewer.name[0] }}
            </div>
            <div class="interviewer-info">
              <div class="interviewer-name">{{ interviewer.name }}</div>
              <div class="interviewer-title">{{ interviewer.title }}</div>
            </div>
            <div class="interviewer-actions">
              <button class="btn-manage" @click.stop="openManageDialog(interviewer)">
                <el-icon :size="14"><Clock /></el-icon>
              </button>
              <button class="btn-delete-interviewer" @click.stop="confirmDeleteInterviewer(interviewer)">
                <el-icon :size="12"><Close /></el-icon>
              </button>
            </div>
          </div>
        </div>
      </div>

      <!-- 收缩按钮 -->
      <button class="collapse-btn" @click="panelCollapsed = !panelCollapsed">
        <el-icon :size="12">
          <ArrowLeft v-if="!panelCollapsed" />
          <ArrowRight v-else />
        </el-icon>
      </button>
    </div>

    <!-- 右侧周视图日历 -->
    <div class="calendar-main">
      <!-- 周导航 -->
      <div class="week-nav">
        <div class="week-nav-left">
          <button class="nav-btn" @click="prevWeek">
            <el-icon><ArrowLeft /></el-icon>
          </button>
          <span class="week-range">{{ weekRangeText }}</span>
          <button class="nav-btn" @click="nextWeek">
            <el-icon><ArrowRight /></el-icon>
          </button>
        </div>
        <button class="btn-today" @click="goToday">回到本周</button>
      </div>

      <!-- 日历网格 -->
      <div class="calendar-grid">
        <!-- 表头：星期 -->
        <div class="grid-header">
          <div class="time-gutter"></div>
          <div
            v-for="(day, idx) in weekDays"
            :key="idx"
            class="day-header"
            :class="{ today: isToday(day.date) }"
          >
            <span class="day-name">{{ day.name }}</span>
            <span class="day-date">{{ day.dateStr }}</span>
          </div>
        </div>

        <!-- 时间网格 -->
        <div class="grid-body">
          <div v-for="hour in hours" :key="hour" class="grid-row">
            <div class="time-label">{{ hour }}:00</div>
            <div
              v-for="(day, idx) in weekDays"
              :key="idx"
              class="grid-cell"
              :class="{ past: isPast(day.date, hour) }"
            >
              <!-- 可用时段（绿色块） -->
              <div
                v-for="slot in getAvailabilitySlots(day.date, hour)"
                :key="slot.id"
                class="slot-block slot-available"
                :style="{ background: slot.color + '20', borderLeft: '3px solid ' + slot.color }"
              >
                <span class="slot-text">{{ slot.interviewer_name }}</span>
                <button class="btn-delete-slot" @click.stop="confirmDeleteSlot(slot)">
                  <el-icon :size="10"><Close /></el-icon>
                </button>
              </div>

              <!-- 已预约面试（蓝色块） -->
              <div
                v-for="slot in getInterviewSlots(day.date, hour)"
                :key="slot.id"
                class="slot-block slot-interview"
              >
                <span class="slot-text">{{ slot.candidate_name }}</span>
                <span class="slot-sub">{{ slot.interviewer_name }}</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- 添加面试官弹窗 -->
    <AddInterviewerDialog
      v-model:visible="showAddDialog"
      @added="onInterviewerAdded"
    />

    <!-- 管理排期弹窗 -->
    <ManageAvailabilityDialog
      v-model:visible="showManageDialog"
      :interviewer="managingInterviewer"
      :week-start="weekStart"
      @updated="onAvailabilityUpdated"
    />

    <!-- 删除面试官确认弹窗 -->
    <el-dialog
      v-model="showDeleteInterviewerDialog"
      title="确认删除面试官"
      width="360px"
      :close-on-click-modal="false"
    >
      <p class="confirm-text">
        确定要删除面试官 <strong>{{ deletingInterviewer?.name }}</strong> 吗？<br/>
        <span class="confirm-sub">删除后该面试官的所有排期将一并移除。</span>
      </p>
      <template #footer>
        <div class="dialog-footer">
          <button class="btn-cancel" @click="showDeleteInterviewerDialog = false">取消</button>
          <button class="btn-danger" @click="doDeleteInterviewer">确认删除</button>
        </div>
      </template>
    </el-dialog>

    <!-- 删除排期确认弹窗 -->
    <el-dialog
      v-model="showDeleteSlotDialog"
      title="确认删除排期"
      width="360px"
      :close-on-click-modal="false"
    >
      <p class="confirm-text">
        确定要删除以下排期吗？<br/>
        <strong>{{ deletingSlot?.interviewer_name }}</strong>
        <span class="confirm-detail">{{ deletingSlot?.date }} {{ deletingSlot?.start_time }}-{{ deletingSlot?.end_time }}</span>
      </p>
      <template #footer>
        <div class="dialog-footer">
          <button class="btn-cancel" @click="showDeleteSlotDialog = false">取消</button>
          <button class="btn-danger" @click="doDeleteSlot">确认删除</button>
        </div>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
import { ref, computed, watch, onMounted } from 'vue'
import api from '../api/index.js'
import AddInterviewerDialog from '../components/AddInterviewerDialog.vue'
import ManageAvailabilityDialog from '../components/ManageAvailabilityDialog.vue'

const panelCollapsed = ref(false)
const showAddDialog = ref(false)
const showManageDialog = ref(false)
const selectedInterviewer = ref(null)
const managingInterviewer = ref(null)
const showDeleteInterviewerDialog = ref(false)
const deletingInterviewer = ref(null)
const showDeleteSlotDialog = ref(false)
const deletingSlot = ref(null)

const interviewers = ref([])
const availabilitySlots = ref([])
const interviewSlots = ref([])

// 周相关
const weekOffset = ref(0)
const hours = Array.from({ length: 10 }, (_, i) => i + 9)

const weekStart = computed(() => {
  const now = new Date()
  const day = now.getDay() || 7
  const monday = new Date(now)
  monday.setDate(now.getDate() - day + 1 + weekOffset.value * 7)
  monday.setHours(0, 0, 0, 0)
  return monday
})

const weekStartStr = computed(() => {
  const d = weekStart.value
  return `${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`
})

const weekDays = computed(() => {
  const days = []
  const dayNames = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']
  for (let i = 0; i < 7; i++) {
    const d = new Date(weekStart.value)
    d.setDate(d.getDate() + i)
    days.push({
      name: dayNames[i],
      date: d,
      dateStr: `${d.getMonth() + 1}/${d.getDate()}`
    })
  }
  return days
})

const weekRangeText = computed(() => {
  const start = weekStart.value
  const end = new Date(start)
  end.setDate(start.getDate() + 6)
  const fmt = (d) => `${d.getFullYear()}年${d.getMonth() + 1}月${d.getDate()}日`
  return `${fmt(start)} - ${fmt(end)}`
})

// ========== API 调用 ==========

async function fetchInterviewers() {
  try {
    const res = await api.get('/interviewers')
    interviewers.value = res.data.data
  } catch (e) {
    console.error('获取面试官列表失败', e)
  }
}

async function fetchWeekCalendar() {
  try {
    const res = await api.get('/calendar/week', { params: { start_date: weekStartStr.value } })
    availabilitySlots.value = res.data.availability.map(s => ({
      ...s,
      color: s.interviewer_color
    }))
    interviewSlots.value = res.data.interviews
  } catch (e) {
    console.error('获取周日历数据失败', e)
  }
}

onMounted(() => {
  fetchInterviewers()
  fetchWeekCalendar()
})

watch(weekStartStr, () => {
  fetchWeekCalendar()
})

// ========== 视图逻辑 ==========

function isToday(date) {
  const today = new Date()
  return date.toDateString() === today.toDateString()
}

function isPast(date, hour) {
  const now = new Date()
  const cellTime = new Date(date)
  cellTime.setHours(hour + 1, 0, 0, 0)
  return cellTime < now
}

function getAvailabilitySlots(date, hour) {
  const dateStr = `${date.getFullYear()}-${String(date.getMonth()+1).padStart(2,'0')}-${String(date.getDate()).padStart(2,'0')}`
  return availabilitySlots.value.filter(s => {
    if (s.date !== dateStr) return false
    const startH = parseInt(s.start_time.split(':')[0])
    const endH = parseInt(s.end_time.split(':')[0])
    return hour >= startH && hour < endH
  }).filter(s => {
    if (selectedInterviewer.value === null) return true
    return s.interviewer_id === selectedInterviewer.value
  })
}

function getInterviewSlots(date, hour) {
  const dateStr = `${date.getFullYear()}-${String(date.getMonth()+1).padStart(2,'0')}-${String(date.getDate()).padStart(2,'0')}`
  return interviewSlots.value.filter(s => {
    if (s.date !== dateStr) return false
    const startH = parseInt(s.start_time.split(':')[0])
    return hour === startH
  })
}

function selectInterviewer(id) {
  selectedInterviewer.value = selectedInterviewer.value === id ? null : id
}

function prevWeek() { weekOffset.value-- }
function nextWeek() { weekOffset.value++ }
function goToday() { weekOffset.value = 0 }

function openManageDialog(interviewer) {
  managingInterviewer.value = interviewer
  showManageDialog.value = true
}

// ========== 添加面试官 ==========

async function onInterviewerAdded(newInterviewer) {
  try {
    const res = await api.post('/interviewers', {
      name: newInterviewer.name,
      title: newInterviewer.title,
      department: newInterviewer.department,
      color: newInterviewer.color
    })
    interviewers.value.push(res.data.data)
  } catch (e) {
    console.error('添加面试官失败', e)
  }
}

// ========== 排期管理保存 ==========

async function onAvailabilityUpdated(data) {
  if (!data || !data.interviewer_id || !data.slots || data.slots.length === 0) return
  try {
    await api.post(`/interviewers/${data.interviewer_id}/availability/batch`, {
      slots: data.slots
    })
    await fetchWeekCalendar()
  } catch (e) {
    console.error('添加排期失败', e)
  }
}

// ========== 删除面试官 ==========

function confirmDeleteInterviewer(interviewer) {
  deletingInterviewer.value = interviewer
  showDeleteInterviewerDialog.value = true
}

async function doDeleteInterviewer() {
  if (!deletingInterviewer.value) return
  try {
    await api.delete(`/interviewers/${deletingInterviewer.value.id}`)
    interviewers.value = interviewers.value.filter(i => i.id !== deletingInterviewer.value.id)
    availabilitySlots.value = availabilitySlots.value.filter(s => s.interviewer_id !== deletingInterviewer.value.id)
    if (selectedInterviewer.value === deletingInterviewer.value.id) {
      selectedInterviewer.value = null
    }
  } catch (e) {
    console.error('删除面试官失败', e)
  }
  showDeleteInterviewerDialog.value = false
  deletingInterviewer.value = null
}

// ========== 删除排期 ==========

function confirmDeleteSlot(slot) {
  deletingSlot.value = slot
  showDeleteSlotDialog.value = true
}

async function doDeleteSlot() {
  if (!deletingSlot.value) return
  try {
    await api.delete(`/availability/${deletingSlot.value.id}`)
    availabilitySlots.value = availabilitySlots.value.filter(s => s.id !== deletingSlot.value.id)
  } catch (e) {
    console.error('删除排期失败', e)
  }
  showDeleteSlotDialog.value = false
  deletingSlot.value = null
}
</script>

<style scoped>
.calendar-page {
  display: flex;
  gap: 0;
  height: calc(100vh - 120px);
  position: relative;
}

/* 面试官面板 */
.interviewer-panel {
  width: 240px;
  min-width: 240px;
  background: #fff;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  display: flex;
  position: relative;
  transition: width 0.3s ease, min-width 0.3s ease, opacity 0.3s ease;
  overflow: visible;
}

.interviewer-panel.collapsed {
  width: 0;
  min-width: 0;
  border: none;
}

.panel-content {
  width: 240px;
  padding: 20px 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  overflow: hidden;
}

.panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.panel-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-primary);
}

.btn-add-interviewer {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  width: 100%;
  padding: 10px;
  border: 1px dashed var(--border);
  border-radius: var(--radius-sm);
  background: var(--bg);
  color: var(--text-secondary);
  font-size: 13px;
  cursor: pointer;
  transition: all 0.15s ease;
}

.btn-add-interviewer:hover {
  border-color: var(--primary);
  color: var(--primary);
  background: var(--primary-light);
}

.interviewer-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.interviewer-card {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border-radius: var(--radius-sm);
  cursor: pointer;
  transition: all 0.15s ease;
  border: 1px solid transparent;
}

.interviewer-card:hover {
  background: var(--bg);
}

.interviewer-card.active {
  background: var(--primary-light);
  border-color: var(--primary);
}

.interviewer-avatar {
  width: 32px;
  height: 32px;
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #fff;
  font-size: 13px;
  font-weight: 600;
  flex-shrink: 0;
}

.interviewer-info {
  flex: 1;
  min-width: 0;
}

.interviewer-name {
  font-size: 13px;
  font-weight: 500;
  color: var(--text-primary);
}

.interviewer-title {
  font-size: 11px;
  color: var(--text-muted);
}

.interviewer-actions {
  display: flex;
  align-items: center;
  gap: 2px;
  flex-shrink: 0;
}

.btn-manage {
  width: 26px;
  height: 26px;
  border: none;
  background: transparent;
  border-radius: 6px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--text-muted);
  cursor: pointer;
  transition: all 0.15s ease;
}

.btn-manage:hover {
  background: var(--border);
  color: var(--text-primary);
}

.btn-delete-interviewer {
  width: 22px;
  height: 22px;
  border: none;
  background: transparent;
  border-radius: 5px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--text-muted);
  cursor: pointer;
  transition: all 0.15s ease;
}

.btn-delete-interviewer:hover {
  background: #FEF2F2;
  color: #DC2626;
}

/* 收缩按钮 */
.collapse-btn {
  position: absolute;
  right: -14px;
  top: 50%;
  transform: translateY(-50%);
  width: 28px;
  height: 28px;
  border: 1px solid var(--border);
  background: #fff;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  z-index: 10;
  box-shadow: var(--shadow-sm);
  color: var(--text-muted);
  transition: all 0.15s ease;
}

.interviewer-panel.collapsed .collapse-btn {
  right: -28px;
}

.collapse-btn:hover {
  border-color: var(--primary);
  color: var(--primary);
  box-shadow: var(--shadow-md);
}

/* 日历主区域 */
.calendar-main {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 16px;
  margin-left: 20px;
  min-width: 0;
}

.interviewer-panel.collapsed + .calendar-main {
  margin-left: 20px;
}

/* 周导航 */
.week-nav {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.week-nav-left {
  display: flex;
  align-items: center;
  gap: 12px;
}

.nav-btn {
  width: 32px;
  height: 32px;
  border: 1px solid var(--border);
  background: #fff;
  border-radius: 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  color: var(--text-secondary);
  transition: all 0.15s ease;
}

.nav-btn:hover {
  border-color: var(--primary);
  color: var(--primary);
}

.week-range {
  font-size: 15px;
  font-weight: 600;
  color: var(--text-primary);
}

.btn-today {
  padding: 7px 14px;
  border: 1px solid var(--border);
  background: #fff;
  border-radius: 7px;
  font-size: 12px;
  font-weight: 500;
  color: var(--text-secondary);
  cursor: pointer;
  transition: all 0.15s ease;
}

.btn-today:hover {
  border-color: var(--primary);
  color: var(--primary);
}

/* 日历网格 */
.calendar-grid {
  flex: 1;
  background: #fff;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.grid-header {
  display: grid;
  grid-template-columns: 56px repeat(7, 1fr);
  border-bottom: 1px solid var(--border);
}

.time-gutter {
  background: var(--bg);
}

.day-header {
  padding: 12px 8px;
  text-align: center;
  display: flex;
  flex-direction: column;
  gap: 2px;
  border-left: 1px solid var(--border);
}

.day-header.today {
  background: var(--primary-light);
}

.day-name {
  font-size: 11px;
  font-weight: 600;
  color: var(--text-muted);
  text-transform: uppercase;
}

.day-header.today .day-name {
  color: var(--primary);
}

.day-date {
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary);
}

.day-header.today .day-date {
  color: var(--primary);
}

/* 网格主体 */
.grid-body {
  flex: 1;
  overflow-y: auto;
}

.grid-row {
  display: grid;
  grid-template-columns: 56px repeat(7, 1fr);
  min-height: 52px;
  border-bottom: 1px solid #F1F5F9;
}

.time-label {
  padding: 4px 8px;
  font-size: 11px;
  color: var(--text-muted);
  text-align: right;
  background: var(--bg);
  border-right: 1px solid var(--border);
}

.grid-cell {
  border-left: 1px solid #F1F5F9;
  padding: 2px;
  position: relative;
  min-height: 52px;
}

.grid-cell.past {
  background: #FAFBFC;
}

/* 时间段块 */
.slot-block {
  padding: 3px 6px;
  border-radius: 4px;
  margin-bottom: 2px;
  font-size: 11px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  white-space: nowrap;
}

.slot-available {
  cursor: default;
}

.slot-text {
  font-weight: 500;
  color: var(--text-primary);
  overflow: hidden;
  text-overflow: ellipsis;
}

.btn-delete-slot {
  width: 16px;
  height: 16px;
  border: none;
  background: transparent;
  border-radius: 3px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: inherit;
  cursor: pointer;
  opacity: 0;
  transition: all 0.15s ease;
  flex-shrink: 0;
}

.slot-block:hover .btn-delete-slot {
  opacity: 0.6;
}

.btn-delete-slot:hover {
  opacity: 1 !important;
  background: rgba(220, 38, 38, 0.1);
  color: #DC2626;
}

.slot-sub {
  font-size: 10px;
  color: var(--text-muted);
  margin-left: 4px;
}

.slot-interview {
  background: #EFF6FF;
  border-left: 3px solid #2563EB;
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

.confirm-detail {
  display: inline-block;
  margin-left: 6px;
  font-size: 12px;
  color: var(--text-secondary);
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
