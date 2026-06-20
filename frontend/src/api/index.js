const BASE = '/api'
let activeSessionId = null

async function request(url, options = {}) {
  const res = await fetch(`${BASE}${url}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  if (!res.ok) {
    let message = `HTTP ${res.status}`
    try {
      const error = await res.json()
      message = error.message || error.detail?.message || message
    } catch {
      // Keep the HTTP status when the response is not JSON.
    }
    throw new Error(message)
  }
  const json = await res.json()
  if (typeof json.code === 'number' && json.code !== 0) {
    throw new Error(json.message || `业务错误 ${json.code}`)
  }
  return json.data ?? json
}

// Light
export const getLightStatus = () => request('/light/status')
export const controlLight = (cmd) =>
  request('/light/control', { method: 'POST', body: JSON.stringify(cmd) })

// Study
export async function startStudy() {
  const data = await request('/study/start', { method: 'POST' })
  activeSessionId = data.sessionId ?? null
  return data
}

export async function endStudy() {
  const data = await request('/study/end', { method: 'POST' })
  activeSessionId = null
  return data
}

export const getStudyStatus = () => request('/study/status')
export const updateStudyState = (state) =>
  request(`/study/state?state=${encodeURIComponent(state)}`, { method: 'POST' })

// AI
export const chatWithAI = (message, context = null, sessionId = activeSessionId) =>
  request('/ai/chat', {
    method: 'POST',
    body: JSON.stringify({ message, context, sessionId }),
  })
export const getPresetMessages = () => request('/ai/preset')
export const getReportSummary = (sessionId) =>
  request('/ai/report-summary', {
    method: 'POST',
    body: JSON.stringify({ sessionId }),
  })
export const clearAiSession = (sessionId) =>
  request(`/ai/session/clear?sessionId=${encodeURIComponent(sessionId)}`, {
    method: 'POST',
  })

// Report
export const getTodayReport = () => request('/report/today')
export const getHabitProfile = () => request('/report/habits')
export const getSessionReport = (sessionId) => request(`/report/session/${sessionId}`)
export const getSystemHealth = () => request('/report/health')
