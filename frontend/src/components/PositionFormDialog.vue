<template>
  <el-dialog
    :model-value="visible"
    @update:model-value="$emit('update:visible', $event)"
    :title="isEdit ? '编辑岗位' : '创建岗位'"
    width="520px"
    :close-on-click-modal="false"
  >
    <div class="form-body">
      <div class="form-row">
        <div class="form-group flex-1">
          <label class="form-label">岗位名称 <span class="required">*</span></label>
          <el-input v-model="form.title" placeholder="如：Python后端开发工程师" size="small" />
        </div>
      </div>

      <div class="form-row">
        <div class="form-group flex-1">
          <label class="form-label">部门</label>
          <el-input v-model="form.department" placeholder="如：技术部" size="small" />
        </div>
        <div class="form-group flex-1">
          <label class="form-label">工作地点</label>
          <el-input v-model="form.location" placeholder="如：北京" size="small" />
        </div>
      </div>

      <div class="form-row">
        <div class="form-group flex-1">
          <label class="form-label">薪资范围</label>
          <el-input v-model="form.salary_range" placeholder="如：25-40K" size="small" />
        </div>
        <div class="form-group flex-1">
          <label class="form-label">学历要求</label>
          <el-select v-model="form.education_req" placeholder="选择" size="small" style="width: 100%" clearable>
            <el-option label="不限" value="不限" />
            <el-option label="大专" value="大专" />
            <el-option label="本科" value="本科" />
            <el-option label="硕士" value="硕士" />
            <el-option label="博士" value="博士" />
          </el-select>
        </div>
      </div>

      <div class="form-row">
        <div class="form-group flex-1">
          <label class="form-label">最低经验（年）</label>
          <el-input-number v-model="form.min_experience" :min="0" :max="30" :step="0.5" size="small" style="width: 100%" />
        </div>
        <div class="form-group flex-1">
          <label class="form-label">最高经验（年）</label>
          <el-input-number v-model="form.max_experience" :min="0" :max="30" :step="0.5" size="small" style="width: 100%" />
        </div>
      </div>

      <div class="form-group">
        <label class="form-label">必备技能</label>
        <el-input
          v-model="form.required_skills"
          type="textarea"
          :rows="2"
          placeholder="如：Python, FastAPI, MySQL"
          size="small"
        />
      </div>

      <div class="form-group">
        <label class="form-label">加分技能</label>
        <el-input
          v-model="form.preferred_skills"
          type="textarea"
          :rows="2"
          placeholder="如：Redis, Docker, K8s"
          size="small"
        />
      </div>

      <div class="form-group">
        <label class="form-label">岗位描述</label>
        <el-input
          v-model="form.description"
          type="textarea"
          :rows="3"
          placeholder="岗位职责与要求描述..."
          size="small"
        />
      </div>

      <div class="form-group">
        <label class="form-label">负责 HR</label>
        <el-input v-model="form.hr_name" placeholder="如：王洋" size="small" />
      </div>

      <div class="form-group">
        <label class="form-label">面试形式</label>
        <el-radio-group v-model="form.interview_mode" size="small">
          <el-radio value="offline">线下面试</el-radio>
          <el-radio value="online">线上面试</el-radio>
        </el-radio-group>
        <span class="form-hint">发送面试卡片时会自动切换到该模式（无条件点击，若已选中不产生副作用）</span>
      </div>

      <div class="form-group">
        <div class="switch-row">
          <label class="form-label">Agent 自动约面</label>
          <el-switch v-model="form.auto_schedule_interview" size="small" />
        </div>
      </div>

      <div class="form-group">
        <div class="switch-row">
          <label class="form-label">自动拒绝 C/D 候选人</label>
          <el-switch v-model="form.auto_reject_low_score" size="small" />
        </div>
        <span class="form-hint">开启后，评分为 C 或 D 的候选人将被 Agent 自动标记为「不合适」</span>
      </div>

      <div v-if="form.auto_schedule_interview" class="form-group">
        <label class="form-label">固定面试时间段</label>
        <div class="schedule-list">
          <div v-for="(slot, idx) in form.interview_schedule" :key="idx" class="schedule-item">
            <el-select v-model="slot.day_of_week" placeholder="星期" size="small" style="width: 100px">
              <el-option v-for="d in dayOptions" :key="d.value" :label="d.label" :value="d.value" />
            </el-select>
            <el-time-select
              v-model="slot.start_time"
              :start="'08:00'"
              :end="'22:00'"
              :step="'00:30'"
              placeholder="开始"
              size="small"
              style="width: 110px"
            />
            <span class="schedule-sep">~</span>
            <el-time-select
              v-model="slot.end_time"
              :start="slot.start_time || '08:00'"
              :end="'22:00'"
              :step="'00:30'"
              placeholder="结束"
              size="small"
              style="width: 110px"
            />
            <button class="btn-remove-slot" @click="removeSlot(idx)" type="button">
              <el-icon :size="14"><Close /></el-icon>
            </button>
          </div>
          <button class="btn-add-slot" @click="addSlot" type="button">
            <el-icon :size="12"><Plus /></el-icon>
            添加时段
          </button>
        </div>
      </div>
    </div>

    <template #footer>
      <div class="dialog-footer">
        <button class="btn-cancel" @click="$emit('update:visible', false)">取消</button>
        <button class="btn-confirm" @click="handleSubmit" :disabled="!form.title.trim()">
          {{ isEdit ? '保存' : '创建' }}
        </button>
      </div>
    </template>
  </el-dialog>
</template>

<script setup>
import { ref, watch, computed } from 'vue'

const props = defineProps({
  visible: Boolean,
  position: Object
})

const emit = defineEmits(['update:visible', 'submitted'])

const isEdit = computed(() => !!props.position)

const dayOptions = [
  { label: '周一', value: 1 },
  { label: '周二', value: 2 },
  { label: '周三', value: 3 },
  { label: '周四', value: 4 },
  { label: '周五', value: 5 },
  { label: '周六', value: 6 },
  { label: '周日', value: 7 },
]

const defaultForm = () => ({
  title: '',
  department: '',
  location: '',
  salary_range: '',
  education_req: '',
  min_experience: null,
  max_experience: null,
  required_skills: '',
  preferred_skills: '',
  description: '',
  hr_name: '',
  auto_schedule_interview: false,
  interview_schedule: [],
  auto_reject_low_score: true,
  interview_mode: 'offline'
})

const form = ref(defaultForm())

function addSlot() {
  form.value.interview_schedule.push({ day_of_week: null, start_time: '', end_time: '' })
}

function removeSlot(idx) {
  form.value.interview_schedule.splice(idx, 1)
}

watch(() => props.visible, (val) => {
  if (val) {
    if (props.position) {
      form.value = {
        title: props.position.title || '',
        department: props.position.department || '',
        location: props.position.location || '',
        salary_range: props.position.salary_range || '',
        education_req: props.position.education_req || '',
        min_experience: props.position.min_experience,
        max_experience: props.position.max_experience,
        required_skills: Array.isArray(props.position.required_skills)
          ? props.position.required_skills.join(', ')
          : (props.position.required_skills || ''),
        preferred_skills: Array.isArray(props.position.preferred_skills)
          ? props.position.preferred_skills.join(', ')
          : (props.position.preferred_skills || ''),
        description: props.position.description || '',
        hr_name: props.position.hr_name || '',
        auto_schedule_interview: !!props.position.auto_schedule_interview,
        interview_schedule: Array.isArray(props.position.interview_schedule)
          ? props.position.interview_schedule.map(s => ({ ...s }))
          : [],
        auto_reject_low_score: props.position.auto_reject_low_score !== false,
        interview_mode: props.position.interview_mode === 'online' ? 'online' : 'offline'
      }
    } else {
      form.value = defaultForm()
    }
  }
})

function handleSubmit() {
  if (!form.value.title.trim()) return
  const data = { ...form.value, id: props.position?.id }
  // 技能字段：文本转数组传给后端
  if (typeof data.required_skills === 'string') {
    data.required_skills = data.required_skills.split(/[,，]/).map(s => s.trim()).filter(Boolean)
  }
  if (typeof data.preferred_skills === 'string') {
    data.preferred_skills = data.preferred_skills.split(/[,，]/).map(s => s.trim()).filter(Boolean)
  }
  // 未开启自动约面时清空时段
  if (!data.auto_schedule_interview) {
    data.interview_schedule = []
  }
  emit('submitted', data)
  emit('update:visible', false)
}
</script>

<style scoped>
.form-body {
  display: flex;
  flex-direction: column;
  gap: 14px;
  max-height: 60vh;
  overflow-y: auto;
  padding-right: 4px;
}

.form-row {
  display: flex;
  gap: 12px;
}

.flex-1 {
  flex: 1;
}

.form-group {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.form-label {
  font-size: 12px;
  font-weight: 500;
  color: var(--text-secondary);
}

.required {
  color: #DC2626;
}

.dialog-footer {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}

.btn-cancel, .btn-confirm {
  padding: 7px 18px;
  border-radius: 6px;
  font-size: 13px;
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

.btn-confirm:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.switch-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.form-hint {
  font-size: 11px;
  color: var(--text-muted);
  margin-top: 2px;
}

.schedule-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.schedule-item {
  display: flex;
  align-items: center;
  gap: 8px;
}

.schedule-sep {
  color: var(--text-muted);
  font-size: 13px;
}

.btn-remove-slot {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  border: 1px solid var(--border);
  border-radius: 4px;
  background: #fff;
  color: var(--text-muted);
  cursor: pointer;
  transition: all 0.15s ease;
}

.btn-remove-slot:hover {
  border-color: #DC2626;
  color: #DC2626;
  background: #FEF2F2;
}

.btn-add-slot {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 5px 12px;
  border: 1px dashed var(--border);
  border-radius: 6px;
  background: #fff;
  font-size: 12px;
  font-weight: 500;
  color: var(--text-secondary);
  cursor: pointer;
  transition: all 0.15s ease;
  width: fit-content;
}

.btn-add-slot:hover {
  border-color: var(--primary);
  color: var(--primary);
}
</style>
