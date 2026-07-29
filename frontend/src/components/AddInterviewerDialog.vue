<template>
  <el-dialog
    :model-value="visible"
    @update:model-value="$emit('update:visible', $event)"
    title="添加面试官"
    width="420px"
    :close-on-click-modal="false"
    class="add-interviewer-dialog"
  >
    <div class="form-body">
      <div class="form-group">
        <label class="form-label">姓名 <span class="required">*</span></label>
        <el-input v-model="form.name" placeholder="输入面试官姓名" />
      </div>
      <div class="form-group">
        <label class="form-label">职位</label>
        <el-input v-model="form.title" placeholder="如：技术总监、产品经理" />
      </div>
      <div class="form-group">
        <label class="form-label">部门</label>
        <el-input v-model="form.department" placeholder="如：技术部、产品部" />
      </div>
    </div>

    <template #footer>
      <div class="dialog-footer">
        <button class="btn-cancel" @click="$emit('update:visible', false)">取消</button>
        <button class="btn-confirm" @click="handleAdd" :disabled="!form.name.trim()">添加</button>
      </div>
    </template>
  </el-dialog>
</template>

<script setup>
import { ref, watch } from 'vue'

const props = defineProps({
  visible: Boolean
})

const emit = defineEmits(['update:visible', 'added'])

const colors = ['#2563EB', '#7C3AED', '#16A34A', '#D97706', '#DC2626', '#0891B2']

const form = ref({
  name: '',
  title: '',
  department: ''
})

watch(() => props.visible, (val) => {
  if (val) {
    form.value = { name: '', title: '', department: '' }
  }
})

function handleAdd() {
  if (!form.value.name.trim()) return

  const newInterviewer = {
    name: form.value.name.trim(),
    title: form.value.title.trim() || null,
    department: form.value.department.trim() || null,
    color: colors[Math.floor(Math.random() * colors.length)]
  }

  emit('added', newInterviewer)
  emit('update:visible', false)
}
</script>

<style scoped>
.form-body {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 8px 0;
}

.form-group {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.form-label {
  font-size: 13px;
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
  padding: 8px 20px;
  border-radius: 7px;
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
</style>
