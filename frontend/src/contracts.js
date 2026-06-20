export const LIGHT_MODES = [
  { key: 'focus_white', label: '专注白光', brightness: 200, color: '#ffffff', effect: 'stable' },
  { key: 'night_warm', label: '夜间暖光', brightness: 120, color: '#ffaa55', effect: 'stable' },
  { key: 'eye_care', label: '护眼补光', brightness: 180, color: '#ddeeff', effect: 'stable' },
  { key: 'relax_breath', label: '放松呼吸', brightness: 100, color: '#4488ff', effect: 'breathing' },
  { key: 'alert_blink', label: '提醒闪烁', brightness: 255, color: '#ff4444', effect: 'blink' },
  { key: 'eco_dim', label: '节能模式', brightness: 0, color: '#ffffff', effect: 'stable' },
]

export function normalizeStudyStatus(data) {
  return {
    state: data.state,
    durationSec: data.durationSec,
    lightLux: data.ambientLightLux,
    personPresent: data.personPresent,
    headDown: data.headDown,
    suggestion: data.suggestion || '',
  }
}

export function normalizeTodayReport(data) {
  return {
    totalDurationMin: data.totalDurationMin,
    sessionCount: data.sessionCount,
    headDownCount: data.headDownCount,
    lowLightCount: data.lowLightCount,
    suggestions: data.suggestions || [],
  }
}

export function normalizeDailyDuration(data) {
  const daily = data?.dailyDuration || []
  return {
    labels: daily.map((item) => item.dayOfWeek || item.date?.slice(5) || ''),
    values: daily.map((item) => item.durationMin || 0),
  }
}

export function normalizeHourDistribution(data, startHour = 7, endHour = 23) {
  const distribution = data?.hourDistribution || {}
  const labels = []
  const values = []
  for (let hour = startHour; hour <= endHour; hour++) {
    labels.push(`${hour}:00`)
    values.push(distribution[String(hour)] || 0)
  }
  return { labels, values }
}
