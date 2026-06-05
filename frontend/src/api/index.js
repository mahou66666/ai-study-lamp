const BASE = '/api'

async function request(url, options = {}) {
  const res = await fetch(`${BASE}${url}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  if (!res.ok) {
    const err = await res.text()
    throw new Error(err || `HTTP ${res.status}`)
  }
  return res.json()
}

// Light
export const getLightStatus = () => request('/light/status')
export const controlLight = (cmd) =>
  request('/light/control', { method: 'POST', body: JSON.stringify(cmd) })

// Study
export const startStudy = () =>
  request('/study/start', { method: 'POST' })
export const endStudy = () =>
  request('/study/end', { method: 'POST' })
export const getStudyStatus = () => request('/study/status')

// AI
export const chatWithAI = (message) =>
  request('/ai/chat', { method: 'POST', body: JSON.stringify({ message }) })
export const getPresetMessages = () => request('/ai/preset')

// Report
export const getTodayReport = () => request('/report/today')
export const getHabitProfile = () => request('/report/habits')
export const getSystemHealth = () => request('/report/health')
