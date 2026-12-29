/**
 * API client wrapping all existing FastAPI REST and SSE endpoints.
 * No backend contracts are altered; every view consumes live API data.
 */

async function requestJson(url, options = {}) {
  const res = await fetch(url, options)
  if (!res.ok) {
    let detail = `Request failed (${res.status})`
    try {
      const data = await res.json()
      if (data?.detail) {
        detail = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail)
      }
    } catch {
      // keep default status text
    }
    throw new Error(detail)
  }
  return res.json()
}

export function getHealth() {
  return requestJson('/api/health')
}

export function getConfigSummary() {
  return requestJson('/api/config/summary')
}

export function getCollections() {
  return requestJson('/api/collections').then((d) => d.collections || [])
}

export function createCollection(name, description = '') {
  return requestJson('/api/collections', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name, description }),
  })
}

export function deleteCollection(name) {
  return requestJson(`/api/collections/${encodeURIComponent(name)}`, {
    method: 'DELETE',
  })
}

export function getDocuments(collection = null) {
  const qs =
    collection && collection !== 'all' ? `?collection=${encodeURIComponent(collection)}` : ''
  return requestJson(`/api/documents${qs}`).then((d) => d.documents || [])
}

export function deleteDocument(docId) {
  return requestJson(`/api/documents/${encodeURIComponent(docId)}`, {
    method: 'DELETE',
  })
}

export function searchDocuments(payload) {
  return requestJson('/api/search', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function getChunk(chunkId) {
  return requestJson(`/api/chunks/${encodeURIComponent(chunkId)}`).then((d) => d.chunk)
}

export function getSkills() {
  return requestJson('/api/skills').then((d) => d.skills || [])
}

export function reloadSkills() {
  return requestJson('/api/skills/reload', { method: 'POST' })
}

export function submitFeedback(payload) {
  return requestJson('/api/feedback', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  })
}

export function getFeedback() {
  return requestJson('/api/feedback')
}

export function getTraces(limit = 60) {
  return requestJson(`/api/traces?limit=${limit}`).then((d) => d.traces || [])
}

export function getTraceDetail(traceId) {
  return requestJson(`/api/traces/${encodeURIComponent(traceId)}`).then((d) => d.trace)
}

export function getMcpSnippets() {
  return requestJson('/api/mcp/snippets')
}

export function getEvalLatest() {
  return requestJson('/api/eval/latest')
}

function parseSseFrames(buffer) {
  const normalized = buffer.replace(/\r\n/g, '\n')
  const parts = normalized.split('\n\n')
  const remainder = parts.pop() ?? ''
  const frames = []

  for (const part of parts) {
    if (!part.trim()) continue
    let event = 'message'
    const dataLines = []
    for (const line of part.split('\n')) {
      if (line.startsWith('event:')) event = line.slice(6).trim()
      else if (line.startsWith('data:')) dataLines.push(line.slice(5).trim())
    }
    if (!dataLines.length) continue
    try {
      frames.push({ event, data: JSON.parse(dataLines.join('\n')) })
    } catch {
      // ignore malformed keep-alive chunk
    }
  }
  return { frames, remainder }
}

export async function streamChat(payload, { signal, onMeta, onToken, onDone, onError }) {
  const resp = await fetch('/api/chat/stream', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
    signal,
  })

  if (!resp.ok) {
    let detail = `Server error (${resp.status})`
    try {
      const d = await resp.json()
      if (d?.detail) detail = d.detail
    } catch {
      // ignore
    }
    onError?.(detail)
    return
  }

  const reader = resp.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const { frames, remainder } = parseSseFrames(buffer)
    buffer = remainder

    for (const frame of frames) {
      if (frame.event === 'meta') onMeta?.(frame.data)
      else if (frame.event === 'token') onToken?.(frame.data.delta || '')
      else if (frame.event === 'done') onDone?.(frame.data)
      else if (frame.event === 'error') onError?.(frame.data.detail || 'Streaming error')
    }
  }
}

export async function streamIngest(file, collection, { onProgress, onDone, onError }) {
  const fd = new FormData()
  fd.append('file', file)
  fd.append('collection', (collection || 'default').trim() || 'default')

  const resp = await fetch('/api/ingest/stream', {
    method: 'POST',
    body: fd,
  })

  if (!resp.ok) {
    let detail = `Upload failed (${resp.status})`
    try {
      const d = await resp.json()
      if (d?.detail) detail = d.detail
    } catch {
      // ignore
    }
    onError?.(detail)
    return
  }

  const reader = resp.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const { frames, remainder } = parseSseFrames(buffer)
    buffer = remainder

    for (const frame of frames) {
      if (frame.event === 'done') onDone?.(frame.data)
      else if (frame.data?.progress !== undefined) onProgress?.(frame.data)
    }
  }
}
