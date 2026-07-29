import { defineStore } from 'pinia'
import { ref } from 'vue'
import api from '../api/index.js'

export const useLogsStore = defineStore('logs', () => {
  const logs = ref([])
  let ws = null
  let wsConnected = ref(false)
  let pollTimer = null

  async function loadHistory() {
    try {
      const res = await api.get('/logs', { params: { limit: 200 } })
      logs.value = res.data.logs || []
      console.log('[logs] loadHistory:', logs.value.length, 'entries')
    } catch (e) {
      console.warn('[logs] loadHistory failed:', e.message)
    }
  }

  function connectWs() {
    const wsUrl = `ws://${window.location.hostname || 'localhost'}:8000/api/ws`
    console.log('[logs] connecting WebSocket:', wsUrl)
    ws = new WebSocket(wsUrl)

    ws.onopen = () => {
      console.log('[logs] WebSocket connected')
      wsConnected.value = true
      // WS 连通后停止轮询
      if (pollTimer) {
        clearInterval(pollTimer)
        pollTimer = null
      }
    }

    ws.onmessage = (event) => {
      const msg = JSON.parse(event.data)
      if (msg.type === 'log') {
        logs.value.push(msg.payload)
        if (logs.value.length > 500) {
          logs.value = logs.value.slice(-500)
        }
      }
    }

    ws.onclose = () => {
      console.log('[logs] WebSocket disconnected, will retry in 3s')
      ws = null
      wsConnected.value = false
      // WS 断了，启动轮询兜底
      startPolling()
      setTimeout(connectWs, 3000)
    }

    ws.onerror = () => {
      ws?.close()
    }
  }

  function startPolling() {
    if (pollTimer) return
    pollTimer = setInterval(loadHistory, 5000)
    console.log('[logs] polling fallback started')
  }

  function disconnectWs() {
    if (ws) {
      ws.close()
      ws = null
    }
    if (pollTimer) {
      clearInterval(pollTimer)
      pollTimer = null
    }
  }

  async function clearLogs() {
    try {
      await api.delete('/logs')
      logs.value = []
    } catch {
      // ignore
    }
  }

  return { logs, wsConnected, loadHistory, connectWs, disconnectWs, clearLogs }
})
