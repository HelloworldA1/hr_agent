<template>
  <div class="settings-page">
    <div class="settings-form">
      <!-- 运行平台 -->
      <div class="settings-card">
        <div class="card-header">
          <span class="card-title">运行平台</span>
          <span class="card-desc">选择当前系统平台，不同平台使用不同的桌面自动化方案</span>
        </div>
        <div class="card-body">
          <div class="platform-switch">
            <button
              class="platform-btn"
              :class="{ active: currentPlatform === 'macos' }"
              @click="switchPlatform('macos')"
              :disabled="platformSaving"
            >
              <span class="platform-icon">🍎</span>
              <span class="platform-name">macOS</span>
              <span class="platform-desc">Quartz 截图 · AppleScript · PaddleOCR</span>
            </button>
            <button
              class="platform-btn"
              :class="{ active: currentPlatform === 'windows' }"
              @click="switchPlatform('windows')"
              :disabled="platformSaving"
            >
              <span class="platform-icon">⊞</span>
              <span class="platform-name">Windows</span>
              <span class="platform-desc">Win32 截图 · pywin32 · PaddleOCR</span>
            </button>
          </div>
          <p v-if="platformChanged" class="platform-notice">
            平台已切换，建议重启后端服务使配置生效。
          </p>
        </div>
      </div>

      <!-- LLM 配置 -->
      <div class="settings-card">
        <div class="card-header">
          <span class="card-title">LLM 配置</span>
          <span class="card-desc">配置大语言模型 API 密钥</span>
        </div>
        <div class="card-body">
          <div class="form-item">
            <label class="form-label">API Key</label>
            <div class="input-wrap">
              <input
                :type="showApiKey ? 'text' : 'password'"
                v-model="form.llm_api_key"
                class="form-input"
                placeholder="sk-..."
              />
              <button class="btn-toggle" @click="showApiKey = !showApiKey">
                {{ showApiKey ? '隐藏' : '显示' }}
              </button>
            </div>
          </div>
          <div class="form-item">
            <label class="form-label">Base URL</label>
            <input
              v-model="form.llm_base_url"
              class="form-input"
              placeholder="https://api.openai.com/v1"
            />
          </div>
          <div class="form-row">
            <div class="form-item flex-1">
              <label class="form-label">文本模型</label>
              <div class="select-wrap">
                <select v-model="form.model" class="form-select" :disabled="modelsLoading">
                  <option v-if="modelsLoading" value="">加载中...</option>
                  <option v-for="m in modelList" :key="m" :value="m">{{ m }}</option>
                </select>
                <button class="btn-refresh-models" @click="fetchModels" :disabled="modelsLoading" title="刷新模型列表">↻</button>
              </div>
            </div>
            <div class="form-item flex-1">
              <label class="form-label">视觉模型</label>
              <div class="select-wrap">
                <select v-model="form.vision_model" class="form-select" :disabled="modelsLoading">
                  <option v-if="modelsLoading" value="">加载中...</option>
                  <option v-for="m in modelList" :key="m" :value="m">{{ m }}</option>
                </select>
              </div>
            </div>
          </div>
          <div class="form-row">
            <div class="form-item flex-1">
              <label class="form-label">Pending 扫描模型</label>
              <div class="input-wrap">
                <input v-model="form.scan_llm_model" class="form-input" placeholder="如 kimi-k2.6" />
              </div>
            </div>
            <div class="form-item" style="width: 140px;">
              <label class="form-label">启用 LLM 扫描</label>
              <el-switch v-model="form.scan_llm_enabled" size="small" />
            </div>
          </div>
          <p v-if="modelsError" class="models-error">{{ modelsError }}</p>
        </div>
      </div>

      <!-- 数据库配置 -->
      <div class="settings-card">
        <div class="card-header">
          <span class="card-title">数据库配置</span>
          <span class="card-desc">配置 MySQL 数据库连接参数</span>
        </div>
        <div class="card-body">
          <div class="form-row">
            <div class="form-item flex-1">
              <label class="form-label">主机地址</label>
              <input v-model="form.database.host" class="form-input" placeholder="localhost" />
            </div>
            <div class="form-item" style="width: 120px;">
              <label class="form-label">端口</label>
              <input v-model.number="form.database.port" type="number" class="form-input" placeholder="3306" />
            </div>
          </div>
          <div class="form-row">
            <div class="form-item flex-1">
              <label class="form-label">用户名</label>
              <input v-model="form.database.user" class="form-input" placeholder="root" />
            </div>
            <div class="form-item flex-1">
              <label class="form-label">密码</label>
              <div class="input-wrap">
                <input
                  :type="showDbPass ? 'text' : 'password'"
                  v-model="form.database.password"
                  class="form-input"
                  placeholder="数据库密码"
                />
                <button class="btn-toggle" @click="showDbPass = !showDbPass">
                  {{ showDbPass ? '隐藏' : '显示' }}
                </button>
              </div>
            </div>
          </div>
          <div class="form-item">
            <label class="form-label">数据库名</label>
            <input v-model="form.database.database" class="form-input" placeholder="hr_agent" />
          </div>
        </div>
      </div>

      <!-- 保存按钮 -->
      <div class="form-actions">
        <button class="btn-save" :disabled="saving" @click="handleSave">
          {{ saving ? '保存中...' : '保存配置' }}
        </button>
      </div>
    </div>

    <!-- 屏幕坐标点位配置 -->
    <div class="settings-form" style="margin-top: 32px;">
      <div class="settings-card">
        <div class="card-header" style="flex-direction: row; align-items: center; justify-content: space-between;">
          <div style="display: flex; flex-direction: column; gap: 2px;">
            <span class="card-title">屏幕坐标点位</span>
            <span class="card-desc">BOSS 客户端固定按钮的截图像素坐标（img_x, img_y），迁移到新电脑后需重新测量</span>
          </div>
          <div style="display: flex; align-items: center; gap: 10px;">
            <div class="help-trigger" @mouseenter="showHelp = true" @mouseleave="showHelp = false">
              <span class="help-icon">?</span>
              <div v-show="showHelp" class="help-popover">
                <p class="help-title">点位示意图</p>
                <img :src="'/api/settings/screen_example/set_example_1.png'" class="help-img" />
                <img :src="'/api/settings/screen_example/set_example_2.png'" class="help-img" />
              </div>
            </div>
            <button class="btn-verify" @click="launchVerify" :disabled="verifyLoading">
              {{ verifyLoading ? '验证中...' : '验证点位' }}
            </button>
            <button class="btn-tracker" @click="launchTracker">
              {{ trackerLoading ? '启动中...' : '坐标测量' }}
            </button>
          </div>
        </div>
        <div class="card-body">
          <div class="point-row">
            <label class="point-label">Retina 缩放</label>
            <div class="point-inputs">
              <div class="coord-input-group">
                <span class="coord-prefix">倍率</span>
                <input v-model.number="points.retina_scale" type="number" class="coord-input" />
              </div>
              <span class="retina-hint">Mac Retina = 2，普通屏 = 1</span>
            </div>
          </div>
          <div v-for="p in pointFields" :key="p.key" class="point-row">
            <label class="point-label">{{ p.label }}</label>
            <div class="point-inputs">
              <template v-if="p.type === 'xy'">
                <div class="coord-input-group">
                  <span class="coord-prefix">X</span>
                  <input v-model.number="points[p.key].img_x" type="number" class="coord-input" />
                </div>
                <div class="coord-input-group">
                  <span class="coord-prefix">Y</span>
                  <input v-model.number="points[p.key].img_y" type="number" class="coord-input" />
                </div>
              </template>
              <template v-else-if="p.type === 'region'">
                <div class="coord-input-group">
                  <span class="coord-prefix">X1</span>
                  <input v-model.number="points.refresh_region.x_min" type="number" class="coord-input" />
                </div>
                <div class="coord-input-group">
                  <span class="coord-prefix">Y1</span>
                  <input v-model.number="points.refresh_region.y_min" type="number" class="coord-input" />
                </div>
                <div class="coord-input-group">
                  <span class="coord-prefix">X2</span>
                  <input v-model.number="points.refresh_region.x_max" type="number" class="coord-input" />
                </div>
                <div class="coord-input-group">
                  <span class="coord-prefix">Y2</span>
                  <input v-model.number="points.refresh_region.y_max" type="number" class="coord-input" />
                </div>
              </template>
              <template v-else-if="p.type === 'offset'">
                <div class="coord-input-group">
                  <span class="coord-prefix">dX</span>
                  <input v-model.number="points.refresh_menu_offset.dx" type="number" class="coord-input" />
                </div>
                <div class="coord-input-group">
                  <span class="coord-prefix">dY</span>
                  <input v-model.number="points.refresh_menu_offset.dy" type="number" class="coord-input" />
                </div>
              </template>
            </div>
          </div>
        </div>
      </div>

      <div class="form-actions">
        <button class="btn-save" :disabled="savingPoints" @click="handleSavePoints">
          {{ savingPoints ? '保存中...' : '保存坐标' }}
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted } from 'vue'
import { ElMessage } from 'element-plus'
import api from '../api/index.js'

const showApiKey = ref(false)
const showDbPass = ref(false)
const showHelp = ref(false)
const saving = ref(false)
const savingPoints = ref(false)
const trackerLoading = ref(false)
const verifyLoading = ref(false)
const currentPlatform = ref('macos')
const platformSaving = ref(false)
const platformChanged = ref(false)
const modelList = ref([])
const modelsLoading = ref(false)
const modelsError = ref('')

const form = ref({
  llm_api_key: '',
  llm_base_url: '',
  model: '',
  vision_model: '',
  scan_llm_model: '',
  scan_llm_enabled: false,
  database: {
    host: 'localhost',
    port: 3306,
    user: 'root',
    password: '',
    database: 'hr_agent'
  }
})

const points = ref({
  retina_scale: 2,
  all_button: { img_x: 0, img_y: 0 },
  unread_button: { img_x: 0, img_y: 0 },
  input_box: { img_x: 0, img_y: 0 },
  not_suitable_button: { img_x: 0, img_y: 0 },
  interview_button: { img_x: 0, img_y: 0 },
  interview_mode_offline_radio: { img_x: 0, img_y: 0 },
  interview_mode_online_radio: { img_x: 0, img_y: 0 },
  recommend_tab: { img_x: 0, img_y: 0 },
  recommend_position_filter: { img_x: 0, img_y: 0 },
  messages_tab: { img_x: 0, img_y: 0 },
  close_popup: { img_x: 0, img_y: 0 },
  refresh_region: { x_min: 0, y_min: 0, x_max: 0, y_max: 0 },
  refresh_menu_offset: { dx: 0, dy: 0 }
})

const pointFields = [
  { key: 'all_button', label: '「全部」按钮', type: 'xy' },
  { key: 'unread_button', label: '「未读」按钮', type: 'xy' },
  { key: 'input_box', label: '输入框', type: 'xy' },
  { key: 'not_suitable_button', label: '「不合适」按钮', type: 'xy' },
  { key: 'interview_button', label: '「约面试」按钮', type: 'xy' },
  { key: 'interview_mode_offline_radio', label: '面试卡片「线下面试」单选', type: 'xy' },
  { key: 'interview_mode_online_radio', label: '面试卡片「线上面试」单选', type: 'xy' },
  { key: 'recommend_tab', label: '推荐页 Tab', type: 'xy' },
  { key: 'recommend_position_filter', label: '推荐页岗位筛选下拉', type: 'xy' },
  { key: 'messages_tab', label: '消息页 Tab', type: 'xy' },
  { key: 'close_popup', label: '关闭弹窗(X)', type: 'xy' },
  { key: 'refresh_region', label: '右键刷新区域', type: 'region' },
  { key: 'refresh_menu_offset', label: '刷新菜单偏移', type: 'offset' }
]

const fetchConfig = async () => {
  try {
    const res = await api.get('/settings/config')
    form.value.llm_api_key = res.data.llm_api_key || ''
    form.value.llm_base_url = res.data.llm_base_url || ''
    form.value.database = { ...form.value.database, ...res.data.database }
  } catch (e) {
    console.error('获取配置失败', e)
  }
}

const fetchModel = async () => {
  try {
    const res = await api.get('/settings/model')
    form.value.model = res.data.model || ''
    form.value.vision_model = res.data.vision_model || ''
    form.value.scan_llm_model = res.data.scan_llm_model || ''
    form.value.scan_llm_enabled = !!res.data.scan_llm_enabled
  } catch (e) {
    console.error('获取模型配置失败', e)
  }
}

const fetchModels = async () => {
  modelsLoading.value = true
  modelsError.value = ''
  try {
    const res = await api.get('/settings/models')
    if (res.data.error) {
      modelsError.value = res.data.error
      modelList.value = []
    } else {
      modelList.value = res.data.models || []
      // 确保当前选中的模型在列表中
      if (form.value.model && !modelList.value.includes(form.value.model)) {
        modelList.value.unshift(form.value.model)
      }
      if (form.value.vision_model && !modelList.value.includes(form.value.vision_model)) {
        modelList.value.unshift(form.value.vision_model)
      }
    }
  } catch (e) {
    modelsError.value = '获取模型列表失败: ' + (e.response?.data?.detail || e.message)
  } finally {
    modelsLoading.value = false
  }
}

const fetchPlatform = async () => {
  try {
    const res = await api.get('/settings/platform')
    currentPlatform.value = res.data.platform || 'macos'
  } catch (e) {
    console.error('获取平台配置失败', e)
  }
}

const switchPlatform = async (platform) => {
  if (platform === currentPlatform.value) return
  platformSaving.value = true
  platformChanged.value = false
  try {
    await api.put('/settings/platform', { platform })
    currentPlatform.value = platform
    platformChanged.value = true
    ElMessage.success(`已切换到 ${platform === 'windows' ? 'Windows' : 'macOS'} 平台`)
  } catch (e) {
    ElMessage.error('切换失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    platformSaving.value = false
  }
}

const fetchPoints = async () => {
  try {
    const res = await api.get('/settings/screen_points')
    const d = res.data
    if (d.retina_scale) points.value.retina_scale = d.retina_scale
    for (const key of ['all_button', 'unread_button', 'input_box', 'not_suitable_button',
                       'interview_button', 'interview_mode_offline_radio', 'interview_mode_online_radio',
                       'recommend_tab', 'recommend_position_filter', 'messages_tab', 'close_popup']) {
      if (d[key]) points.value[key] = d[key]
    }
    if (d.refresh_region) points.value.refresh_region = d.refresh_region
    if (d.refresh_menu_offset) points.value.refresh_menu_offset = d.refresh_menu_offset
  } catch (e) {
    console.error('获取坐标失败', e)
  }
}

const handleSave = async () => {
  saving.value = true
  try {
    await api.put('/settings/config', {
      llm_api_key: form.value.llm_api_key,
      llm_base_url: form.value.llm_base_url,
      database: form.value.database
    })
    if (form.value.model || form.value.vision_model) {
      await api.put('/settings/model', {
        model: form.value.model,
        vision_model: form.value.vision_model,
        scan_llm_model: form.value.scan_llm_model || undefined,
        scan_llm_enabled: form.value.scan_llm_enabled
      })
    }
    ElMessage.success('配置已保存')
    await fetchConfig()
  } catch (e) {
    ElMessage.error('保存失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    saving.value = false
  }
}

const handleSavePoints = async () => {
  savingPoints.value = true
  try {
    await api.put('/settings/screen_points', points.value)
    ElMessage.success('坐标已保存')
  } catch (e) {
    ElMessage.error('保存坐标失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    savingPoints.value = false
  }
}

const launchTracker = async () => {
  trackerLoading.value = true
  try {
    await api.post('/settings/launch_mouse_tracker')
    ElMessage.success('坐标测量工具已启动，请切换到 BOSS 客户端桌面')
  } catch (e) {
    ElMessage.error('启动失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    trackerLoading.value = false
  }
}

const launchVerify = async () => {
  verifyLoading.value = true
  try {
    await api.post('/settings/launch_coord_verify')
    ElMessage.success('点位验证已启动，鼠标将依次移动到各坐标点（仅移动不点击）')
  } catch (e) {
    ElMessage.error('启动失败: ' + (e.response?.data?.detail || e.message))
  } finally {
    verifyLoading.value = false
  }
}

onMounted(() => {
  fetchPlatform()
  fetchConfig()
  fetchModel()
  fetchModels()
  fetchPoints()
})
</script>

<style scoped>
.settings-page {
  max-width: 640px;
}

.settings-form {
  display: flex;
  flex-direction: column;
  gap: 20px;
}

.settings-card {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  overflow: visible;
}

.card-header {
  padding: 16px 20px;
  border-bottom: 1px solid var(--border);
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.card-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-primary);
}

.card-desc {
  font-size: 12px;
  color: var(--text-muted);
}

.card-body {
  padding: 20px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.platform-switch {
  display: flex;
  gap: 12px;
}

.platform-btn {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 16px 12px;
  border: 2px solid var(--border);
  border-radius: var(--radius);
  background: #fff;
  cursor: pointer;
  transition: all 0.2s ease;
}

.platform-btn:hover:not(:disabled) {
  border-color: var(--primary);
  background: #F8FAFF;
}

.platform-btn.active {
  border-color: var(--primary);
  background: #EFF6FF;
  box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.1);
}

.platform-btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.platform-icon {
  font-size: 28px;
  line-height: 1;
}

.platform-name {
  font-size: 14px;
  font-weight: 600;
  color: var(--text-primary);
}

.platform-desc {
  font-size: 11px;
  color: var(--text-muted);
  text-align: center;
}

.platform-notice {
  margin: 0;
  padding: 8px 12px;
  background: #FFFBEB;
  border: 1px solid #FDE68A;
  border-radius: var(--radius-sm);
  font-size: 12px;
  color: #92400E;
}

.select-wrap {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.form-select {
  flex: 1;
  min-width: 0;
  padding: 8px 12px;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  font-size: 13px;
  color: var(--text-primary);
  background: #fff;
  outline: none;
  transition: border-color 0.15s ease;
  cursor: pointer;
  font-family: 'SF Mono', 'Fira Code', 'Consolas', monospace;
  text-overflow: ellipsis;
  overflow: hidden;
  white-space: nowrap;
}

.form-select:focus {
  border-color: var(--primary);
  box-shadow: 0 0 0 2px rgba(37, 99, 235, 0.1);
}

.form-select:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.btn-refresh-models {
  width: 32px;
  height: 32px;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  background: #fff;
  font-size: 16px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.15s ease;
  flex-shrink: 0;
}

.btn-refresh-models:hover:not(:disabled) {
  border-color: var(--primary);
  color: var(--primary);
}

.btn-refresh-models:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.models-error {
  margin: 0;
  font-size: 12px;
  color: #DC2626;
}

.form-row {
  display: flex;
  gap: 12px;
}

.form-row .flex-1 {
  min-width: 0;
}

.flex-1 {
  flex: 1;
}

.form-item {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.form-label {
  font-size: 13px;
  font-weight: 500;
  color: var(--text-secondary);
}

.form-input {
  padding: 8px 12px;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  font-size: 13px;
  color: var(--text-primary);
  outline: none;
  transition: border-color 0.15s ease;
  width: 100%;
  font-family: 'SF Mono', 'Fira Code', 'Consolas', monospace;
}

.form-input:focus {
  border-color: var(--primary);
  box-shadow: 0 0 0 2px rgba(37, 99, 235, 0.1);
}

.form-input::placeholder {
  color: var(--text-muted);
  font-family: inherit;
}

.input-wrap {
  position: relative;
  display: flex;
  align-items: center;
}

.input-wrap .form-input {
  padding-right: 60px;
}

.btn-toggle {
  position: absolute;
  right: 8px;
  padding: 2px 8px;
  border: none;
  background: transparent;
  color: var(--primary);
  font-size: 12px;
  cursor: pointer;
  font-weight: 500;
}

.btn-toggle:hover {
  opacity: 0.8;
}

.form-actions {
  display: flex;
  justify-content: flex-end;
}

.btn-save {
  padding: 10px 28px;
  background: var(--primary);
  color: #fff;
  border: none;
  border-radius: var(--radius-sm);
  font-size: 14px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s ease;
}

.btn-save:hover:not(:disabled) {
  background: #1d4ed8;
}

.btn-save:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.btn-tracker {
  padding: 8px 16px;
  background: #F0FDF4;
  color: #16A34A;
  border: 1px solid #16A34A;
  border-radius: var(--radius-sm);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s ease;
  white-space: nowrap;
}

.btn-tracker:hover {
  background: #16A34A;
  color: #fff;
}

.btn-verify {
  padding: 8px 16px;
  background: #EFF6FF;
  color: #2563EB;
  border: 1px solid #2563EB;
  border-radius: var(--radius-sm);
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.15s ease;
  white-space: nowrap;
}

.btn-verify:hover:not(:disabled) {
  background: #2563EB;
  color: #fff;
}

.btn-verify:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.help-trigger {
  position: relative;
  display: inline-flex;
  align-items: center;
}

.help-icon {
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: var(--border);
  color: var(--text-secondary);
  font-size: 12px;
  font-weight: 700;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: help;
  transition: background 0.15s ease;
}

.help-icon:hover {
  background: var(--primary);
  color: #fff;
}

.help-popover {
  position: absolute;
  top: 30px;
  left: 50%;
  transform: translateX(-50%);
  z-index: 1000;
  background: #fff;
  border: 1px solid var(--border);
  border-radius: var(--radius);
  box-shadow: 0 8px 24px rgba(0,0,0,0.12);
  padding: 12px;
  width: 520px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.help-title {
  margin: 0;
  font-size: 13px;
  font-weight: 600;
  color: var(--text-primary);
}

.help-img {
  width: 100%;
  border-radius: 6px;
  border: 1px solid var(--border);
}

.point-row {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 10px 0;
  border-bottom: 1px solid #F1F5F9;
}

.point-row:last-child {
  border-bottom: none;
}

.point-label {
  width: 130px;
  font-size: 13px;
  font-weight: 500;
  color: var(--text-secondary);
  flex-shrink: 0;
}

.point-inputs {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.coord-input-group {
  display: flex;
  align-items: center;
  gap: 4px;
}

.coord-prefix {
  font-size: 11px;
  color: var(--text-muted);
  font-weight: 600;
  width: 28px;
  text-align: right;
}

.coord-input {
  width: 72px;
  padding: 5px 8px;
  border: 1px solid var(--border);
  border-radius: 6px;
  font-size: 13px;
  font-family: 'SF Mono', 'Fira Code', 'Consolas', monospace;
  color: var(--text-primary);
  outline: none;
  transition: border-color 0.15s ease;
}

.coord-input:focus {
  border-color: var(--primary);
  box-shadow: 0 0 0 2px rgba(37, 99, 235, 0.1);
}

.retina-hint {
  font-size: 12px;
  color: var(--text-muted);
  margin-left: 8px;
}
</style>
