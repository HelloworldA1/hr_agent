<template>
  <el-dialog
    :model-value="visible"
    @update:model-value="$emit('update:visible', $event)"
    :title="`管理排期 - ${interviewer?.name || ''}`"
    width="360px"
    :close-on-click-modal="false"
    class="manage-availability-dialog"
  >
    <div class="availability-body">
      <p class="tip">选择日期和时间段，设置可面试的时段。</p>

      <div class="picker-row">
        <div class="picker-field">
          <label class="picker-label">日期</label>
          <el-date-picker
            v-model="selectedDates"
            type="dates"
            placeholder="选择日期"
            format="MM/DD"
            value-format="YYYY-MM-DD"
            :disabled-date="disablePastDates"
            size="small"
            style="width: 100%"
          />
        </div>

        <div class="picker-time-row">
          <div class="picker-field flex-1">
            <label class="picker-label">开始</label>
            <el-time-picker
              v-model="selectedStartTime"
              placeholder="开始"
              format="HH:mm"
              :clearable="false"
              size="small"
              style="width: 100%"
            />
          </div>
          <span class="time-sep">-</span>
          <div class="picker-field flex-1">
            <label class="picker-label">结束</label>
            <el-time-picker
              v-model="selectedEndTime"
              placeholder="结束"
              format="HH:mm"
              :clearable="false"
              :disabled-hours="disabledEndHours"
              :disabled-minutes="disabledEndMinutes"
              size="small"
              style="width: 100%"
            />
          </div>
        </div>
      </div>

      <button
        class="btn-add-slots"
        @click="addSlots"
        :disabled="!selectedDates || selectedDates.length === 0 || !selectedStartTime || !selectedEndTime"
      >
        <el-icon :size="12"><Plus /></el-icon>
        添加时段
      </button>

      <!-- 已添加的时段列表 -->
      <div class="section" v-if="slots.length > 0">
        <div class="section-label">已添加时段</div>
        <div class="slots-list">
          <div v-for="slot in slots" :key="slot.id" class="slot-tag">
            <span>{{ slot.displayText }}</span>
            <button class="btn-remove-slot" @click="removeSlot(slot.id)">
              <el-icon :size="12"><Close /></el-icon>
            </button>
          </div>
        </div>
      </div>
    </div>

    <template #footer>
      <div class="dialog-footer">
        <button class="btn-cancel" @click="$emit('update:visible', false)">关闭</button>
        <button class="btn-confirm" @click="handleSave">保存</button>
      </div>
    </template>
  </el-dialog>
</template>

<script setup>
import { ref, watch } from 'vue'

const props = defineProps({
  visible: Boolean,
  interviewer: Object,
  weekStart: Date
})

const emit = defineEmits(['update:visible', 'updated'])

const dayNames = ['周日', '周一', '周二', '周三', '周四', '周五', '周六']

const selectedDates = ref([])
const selectedStartTime = ref(null)
const selectedEndTime = ref(null)
const slots = ref([])

watch(() => props.visible, (val) => {
  if (val) {
    selectedDates.value = []
    selectedStartTime.value = null
    selectedEndTime.value = null
    slots.value = []
  }
})

watch(selectedStartTime, (val) => {
  if (val && selectedEndTime.value && selectedEndTime.value <= val) {
    selectedEndTime.value = null
  }
})

function disablePastDates(date) {
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  return date < today
}

function disabledEndHours() {
  if (!selectedStartTime.value) return []
  const startH = selectedStartTime.value.getHours()
  return Array.from({ length: startH }, (_, i) => i)
}

function disabledEndMinutes(hour) {
  if (!selectedStartTime.value) return []
  const startH = selectedStartTime.value.getHours()
  const startM = selectedStartTime.value.getMinutes()
  if (hour === startH) {
    return Array.from({ length: startM + 1 }, (_, i) => i)
  }
  return []
}

function formatTime(date) {
  if (!date) return ''
  const h = date.getHours().toString().padStart(2, '0')
  const m = date.getMinutes().toString().padStart(2, '0')
  return `${h}:${m}`
}

function formatDate(dateStr) {
  const d = new Date(dateStr)
  const weekDay = dayNames[d.getDay()]
  return `${d.getMonth() + 1}/${d.getDate()} ${weekDay}`
}

function addSlots() {
  if (!selectedDates.value || selectedDates.value.length === 0 || !selectedStartTime.value || !selectedEndTime.value) return

  const startStr = formatTime(selectedStartTime.value)
  const endStr = formatTime(selectedEndTime.value)

  for (const dateKey of selectedDates.value) {
    const exists = slots.value.some(
      s => s.date === dateKey && s.start_time === startStr && s.end_time === endStr
    )
    if (!exists) {
      slots.value.push({
        id: Date.now().toString() + Math.random(),
        date: dateKey,
        start_time: startStr,
        end_time: endStr,
        displayText: `${formatDate(dateKey)} ${startStr}-${endStr}`
      })
    }
  }

  selectedDates.value = []
  selectedStartTime.value = null
  selectedEndTime.value = null
}

function removeSlot(id) {
  slots.value = slots.value.filter(s => s.id !== id)
}

function handleSave() {
  // 保存前自动将 picker 中未点击"添加"的时段也加入
  if (selectedDates.value && selectedDates.value.length > 0 && selectedStartTime.value && selectedEndTime.value) {
    addSlots()
  }

  if (slots.value.length > 0 && props.interviewer) {
    emit('updated', {
      interviewer_id: props.interviewer.id,
      slots: slots.value.map(s => ({
        date: s.date,
        start_time: s.start_time,
        end_time: s.end_time
      }))
    })
  }
  emit('update:visible', false)
}
</script>

<style scoped>
.availability-body {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.tip {
  margin: 0;
  font-size: 12px;
  color: var(--text-muted);
}

.picker-row {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.picker-time-row {
  display: flex;
  align-items: flex-end;
  gap: 8px;
}

.time-sep {
  font-size: 13px;
  color: var(--text-muted);
  padding-bottom: 6px;
}

.flex-1 {
  flex: 1;
}

.picker-field {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.picker-label {
  font-size: 12px;
  font-weight: 500;
  color: var(--text-secondary);
}

.section {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.section-label {
  font-size: 12px;
  font-weight: 600;
  color: var(--text-secondary);
}

.slots-list {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.slot-tag {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 4px 8px;
  background: #EFF6FF;
  border: 1px solid #BFDBFE;
  border-radius: 5px;
  font-size: 11px;
  font-weight: 500;
  color: #2563EB;
}

.btn-remove-slot {
  width: 18px;
  height: 18px;
  border: none;
  background: transparent;
  border-radius: 4px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: #93C5FD;
  cursor: pointer;
}

.btn-remove-slot:hover {
  background: #DBEAFE;
  color: #DC2626;
}

.btn-add-slots {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 4px;
  width: 100%;
  padding: 7px;
  border: 1px dashed var(--primary);
  border-radius: 6px;
  background: var(--primary-light);
  color: var(--primary);
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s ease;
}

.btn-add-slots:hover {
  background: #DBEAFE;
}

.btn-add-slots:disabled {
  opacity: 0.4;
  cursor: not-allowed;
  border-color: var(--border);
  background: var(--bg);
  color: var(--text-muted);
}

.dialog-footer {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}

.btn-cancel, .btn-confirm {
  padding: 6px 16px;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s ease;
}

.btn-cancel {
  border: 1px solid var(--border);
  background: #fff;
  color: var(--text-secondary);
}

.btn-cancel:hover {
  background: var(--bg);
}

.btn-confirm {
  border: none;
  background: var(--primary);
  color: #fff;
}

.btn-confirm:hover {
  background: #1D4ED8;
}
</style>
