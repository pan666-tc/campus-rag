import request from './request'

// 提问（非流式）：返回 qa_history 实体（含 answer / citations / confidence / shouldReject 等）
// 保留给不需要流式的场景（比如脚本、调试），页面实际走 chatStream
export function chat(data) {
  return request.post('/chat', data)
}

// 问答历史列表
export function fetchHistory() {
  return request.get('/chat/history')
}

/**
 * 流式提问（SSE）
 *
 * 为什么不用 axios / EventSource：
 *   - EventSource 只能 GET，带不了请求体和 Authorization 头；
 *   - axios 在浏览器端拿不到可读的流（XHR 不行）。
 * 所以用 fetch + ReadableStream 手动解析 SSE 的 "data: {...}\n\n" 帧。
 *
 * @param {object} payload {query, topK, threshold}
 * @param {(event: object) => void} onEvent 每收到一个事件回调一次
 */
export async function chatStream(payload, onEvent) {
  const token = localStorage.getItem('token')
  const resp = await fetch('/api/chat/stream', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {})
    },
    body: JSON.stringify(payload)
  })

  if (!resp.ok) {
    const err = new Error(`请求失败：HTTP ${resp.status}`)
    err.status = resp.status
    throw err
  }
  if (!resp.body) {
    throw new Error('当前浏览器不支持流式响应')
  }

  const reader = resp.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''
  let finished = false

  while (!finished) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })

    // SSE 以空行分帧
    let idx
    while ((idx = buffer.indexOf('\n\n')) >= 0) {
      const frame = buffer.slice(0, idx)
      buffer = buffer.slice(idx + 2)
      for (const line of frame.split('\n')) {
        const text = line.trim()
        if (!text.startsWith('data:')) continue
        const json = text.slice(5).trim()
        if (!json) continue
        try {
          const event = JSON.parse(json)
          onEvent(event)
          // history / error 是协议里的收尾事件。不依赖连接 EOF：
          // Vite dev server 的代理不会在上游结束后及时给客户端发结束帧，
          // 只等 EOF 的话页面会一直停在"生成中"。
          if (event.type === 'history' || event.type === 'error') {
            finished = true
          }
        } catch {
          // 单个事件解析失败不影响后续渲染
        }
      }
      if (finished) break
    }
  }

  // 主动释放连接，避免代理侧挂着一个不结束的响应
  if (finished) {
    reader.cancel().catch(() => {})
  }
}
