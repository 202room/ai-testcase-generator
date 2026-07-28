/**
 * API 封装：REST 请求 + WebSocket 连接
 */
const BASE = '/api'

// ═══════════════════════════════════════════════════════════
// REST API
// ═══════════════════════════════════════════════════════════

export async function listProjects() {
  const res = await fetch(`${BASE}/projects`)
  if (!res.ok) throw new Error(`获取项目列表失败: ${res.status}`)
  return res.json()
}

export async function uploadDocument(file) {
  const form = new FormData()
  form.append('file', file)
  const res = await fetch(`${BASE}/projects`, { method: 'POST', body: form })
  if (!res.ok) throw new Error(`上传失败: ${res.status}`)
  return res.json()
}

export async function startGeneration(projectId, acceptSuggestions) {
  const res = await fetch(`${BASE}/projects/${projectId}/generate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ accept_suggestions: acceptSuggestions }),
  })
  if (!res.ok) throw new Error(`启动失败: ${res.status}`)
  return res.json()
}

export async function getProjectStatus(projectId) {
  const res = await fetch(`${BASE}/projects/${projectId}/status`)
  if (!res.ok) throw new Error(`获取状态失败: ${res.status}`)
  return res.json()
}

export async function getProjectFiles(projectId) {
  const res = await fetch(`${BASE}/projects/${projectId}/files`)
  if (!res.ok) throw new Error(`获取文件失败: ${res.status}`)
  return res.json()
}

export function getDownloadUrl(projectId, type) {
  return `${BASE}/projects/${projectId}/download/${type}`
}

// ═══════════════════════════════════════════════════════════
// WebSocket
// ═══════════════════════════════════════════════════════════

/**
 * 创建 WebSocket 连接
 * @param {string} projectId
 * @param {object} handlers - { onMessage, onOpen, onClose, onError }
 * @returns {object} - { send, close }
 */
export function createWebSocket(projectId, handlers = {}) {
  const protocol = location.protocol === 'https:' ? 'wss:' : 'ws:'
  const host = location.host
  const url = `${protocol}//${host}/ws/${projectId}`

  const ws = new WebSocket(url)

  ws.onopen = () => {
    console.log('[WS] connected:', projectId)
    handlers.onOpen?.()
  }

  ws.onmessage = (event) => {
    try {
      const data = JSON.parse(event.data)
      handlers.onMessage?.(data)
    } catch (e) {
      console.error('[WS] parse error:', e)
    }
  }

  ws.onclose = (event) => {
    console.log('[WS] closed:', event.code, event.reason)
    handlers.onClose?.(event)
  }

  ws.onerror = (err) => {
    console.error('[WS] error:', err)
    handlers.onError?.(err)
  }

  return {
    send(data) {
      if (ws.readyState === WebSocket.OPEN) {
        ws.send(JSON.stringify(data))
      }
    },
    close() {
      ws.close()
    },
    get readyState() {
      return ws.readyState
    },
  }
}
