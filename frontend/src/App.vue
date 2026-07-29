<template>
  <el-container class="app-container">
    <el-aside width="220px" class="app-aside">
      <div class="app-logo">
        <el-icon :size="24" color="#2563EB"><Promotion /></el-icon>
        <span class="app-logo-text">HR Agent</span>
      </div>

      <el-menu
        :default-active="activeMenu"
        background-color="transparent"
        text-color="#64748b"
        active-text-color="#2563EB"
        router
        class="app-menu"
      >
        <el-menu-item index="/dashboard">
          <el-icon><Monitor /></el-icon>
          <span>控制台</span>
        </el-menu-item>
        <el-menu-item index="/positions">
          <el-icon><Briefcase /></el-icon>
          <span>岗位管理</span>
        </el-menu-item>
        <el-menu-item index="/reply-templates">
          <el-icon><ChatDotRound /></el-icon>
          <span>话术管理</span>
        </el-menu-item>
        <el-menu-item index="/candidates">
          <el-icon><User /></el-icon>
          <span>候选人</span>
        </el-menu-item>
        <el-menu-item index="/calendar">
          <el-icon><Calendar /></el-icon>
          <span>面试日历</span>
        </el-menu-item>
        <el-menu-item index="/settings">
          <el-icon><Setting /></el-icon>
          <span>系统设置</span>
        </el-menu-item>
      </el-menu>

      <div class="aside-footer">
        <div class="agent-status-pill" :class="agentStatus === 'running' ? 'status-running' : 'status-stopped'">
          <span class="status-dot"></span>
          {{ agentStatus === 'running' ? '运行中' : '已停止' }}
        </div>
      </div>
    </el-aside>

    <el-container>
      <el-header class="app-header">
        <div class="header-left">
          <h1 class="page-title">{{ pageTitle }}</h1>
          <span class="page-subtitle">{{ pageSubtitle }}</span>
        </div>
        <div class="header-right">
        </div>
      </el-header>

      <el-main class="app-main">
        <router-view />
      </el-main>
    </el-container>
  </el-container>
</template>

<script setup>
import { computed, ref, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import api from './api'

const route = useRoute()
const agentStatus = ref('unknown')

const activeMenu = computed(() => {
  if (route.path.startsWith('/candidates/')) return '/candidates'
  return route.path
})

const pageTitle = computed(() => {
  const titles = {
    '/dashboard': '控制台',
    '/positions': '岗位管理',
    '/reply-templates': '话术管理',
    '/candidates': '候选人',
    '/calendar': '面试日历',
    '/settings': '系统设置'
  }
  if (route.path.startsWith('/candidates/')) return '候选人详情'
  return titles[route.path] || 'HR Agent'
})

const pageSubtitle = computed(() => {
  const subtitles = {
    '/dashboard': '实时监控 Agent 运行状态',
    '/positions': '管理招聘岗位及 JD 描述',
    '/candidates': '管理所有候选人流程',
    '/calendar': '查看面试官排期与安排',
    '/settings': '配置 LLM 与数据库连接参数'
  }
  return subtitles[route.path] || ''
})

onMounted(async () => {
  try {
    const res = await api.get('/health')
    agentStatus.value = res.data.agent_running ? 'running' : 'stopped'
  } catch {
    agentStatus.value = 'stopped'
  }
})
</script>

<style>
:root {
  --primary: #2563EB;
  --primary-light: #EFF6FF;
  --bg: #F8FAFC;
  --aside-bg: #FFFFFF;
  --text-primary: #1E293B;
  --text-secondary: #64748B;
  --text-muted: #94A3B8;
  --border: #E2E8F0;
  --shadow-sm: 0 1px 2px rgba(0,0,0,0.05);
  --shadow-md: 0 4px 6px -1px rgba(0,0,0,0.07), 0 2px 4px -2px rgba(0,0,0,0.05);
  --radius: 12px;
  --radius-sm: 8px;
}

* {
  box-sizing: border-box;
}

body {
  margin: 0;
  padding: 0;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', sans-serif;
  background: var(--bg);
  color: var(--text-primary);
  -webkit-font-smoothing: antialiased;
}

.app-container {
  height: 100vh;
}

.app-aside {
  background: var(--aside-bg) !important;
  border-right: 1px solid var(--border);
  display: flex;
  flex-direction: column;
  padding: 0;
  overflow: hidden;
}

.app-logo {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 24px 24px 20px;
}

.app-logo-text {
  font-size: 18px;
  font-weight: 700;
  color: var(--text-primary);
  letter-spacing: -0.3px;
}

.app-menu {
  border: none !important;
  padding: 0 12px;
  flex: 1;
}

.app-menu .el-menu-item {
  height: 44px;
  line-height: 44px;
  border-radius: var(--radius-sm);
  margin-bottom: 4px;
  font-size: 14px;
  font-weight: 500;
  transition: all 0.15s ease;
}

.app-menu .el-menu-item:hover {
  background: var(--primary-light) !important;
  color: var(--primary) !important;
}

.app-menu .el-menu-item.is-active {
  background: var(--primary-light) !important;
  color: var(--primary) !important;
  font-weight: 600;
}

.aside-footer {
  padding: 16px 20px;
  border-top: 1px solid var(--border);
}

.agent-status-pill {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border-radius: 20px;
  font-size: 12px;
  font-weight: 500;
}

.agent-status-pill.status-running {
  background: #F0FDF4;
  color: #16A34A;
}

.agent-status-pill.status-stopped {
  background: #FEF2F2;
  color: #DC2626;
}

.status-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: currentColor;
  animation: pulse 2s infinite;
}

@keyframes pulse {
  0%, 100% { opacity: 1; }
  50% { opacity: 0.5; }
}

.app-header {
  background: transparent;
  border-bottom: none;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 24px 32px 8px !important;
  height: auto !important;
}

.header-left {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.page-title {
  margin: 0;
  font-size: 22px;
  font-weight: 700;
  color: var(--text-primary);
  letter-spacing: -0.3px;
}

.page-subtitle {
  font-size: 13px;
  color: var(--text-muted);
}

.header-search .el-input__wrapper {
  border-radius: 8px;
  box-shadow: 0 0 0 1px var(--border) !important;
}

.app-main {
  padding: 20px 32px !important;
  background: var(--bg);
  overflow-y: auto;
}

/* Element Plus overrides for cleaner look */
.el-card {
  border: 1px solid var(--border);
  border-radius: var(--radius) !important;
  box-shadow: var(--shadow-sm) !important;
}

.el-card__header {
  border-bottom: 1px solid var(--border);
  padding: 16px 20px;
  font-size: 14px;
  font-weight: 600;
  color: var(--text-secondary);
}

.el-card__body {
  padding: 20px;
}

.el-table {
  border-radius: var(--radius) !important;
  overflow: hidden;
}

.el-table th.el-table__cell {
  background: var(--bg) !important;
  font-weight: 600;
  font-size: 12px;
  color: var(--text-muted);
  text-transform: uppercase;
  letter-spacing: 0.5px;
}

.el-tag {
  border-radius: 6px;
  border: none;
  font-weight: 500;
}
</style>
