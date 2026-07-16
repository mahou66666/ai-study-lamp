import { describe, expect, it } from 'vitest'

import {
  LIGHT_MODES,
  normalizeDailyDuration,
  normalizeHourDistribution,
  normalizeStudyStatus,
  normalizeTodayReport,
} from './contracts.js'

describe('frontend contracts', () => {
  it('locks the six backend light modes and effects', () => {
    expect(LIGHT_MODES.map((item) => item.key)).toEqual([
      'focus_white',
      'night_warm',
      'eye_care',
      'relax_breath',
      'alert_blink',
      'eco_dim',
    ])
    expect(LIGHT_MODES.map((item) => item.effect)).toEqual([
      'stable',
      'stable',
      'stable',
      'breathing',
      'blink',
      'stable',
    ])
    expect(LIGHT_MODES.map((item) => item.color)).toEqual([
      '#ffffff',
      '#ff9933',
      '#b8d8ff',
      '#4488ff',
      '#ff4444',
      '#ffffff',
    ])
    expect(LIGHT_MODES.every((item) => /^#[0-9a-f]{6}$/i.test(item.color))).toBe(true)
  })

  it('maps the frozen study status fields', () => {
    expect(normalizeStudyStatus({
      state: 'focus',
      durationSec: 12,
      ambientLightLux: 200,
      personPresent: true,
      headDown: false,
      suggestion: '光线略暗',
    })).toEqual({
      state: 'focus',
      durationSec: 12,
      lightLux: 200,
      personPresent: true,
      headDown: false,
      suggestion: '光线略暗',
    })
  })

  it('maps report and habit fields without legacy aliases', () => {
    const report = normalizeTodayReport({
      totalDurationMin: 45,
      sessionCount: 2,
      headDownCount: 1,
      lowLightCount: 3,
      suggestions: [{ advice: '保持坐姿', time: '20:30' }],
    })
    expect(report.totalDurationMin).toBe(45)
    expect(report.suggestions[0].advice).toBe('保持坐姿')

    expect(normalizeDailyDuration({
      dailyDuration: [
        { dayOfWeek: '周一', durationMin: 20 },
        { dayOfWeek: '周二', durationMin: 30 },
      ],
    })).toEqual({
      labels: ['周一', '周二'],
      values: [20, 30],
    })

    const hourly = normalizeHourDistribution({ hourDistribution: { 7: 15, 23: 5 } })
    expect(hourly.values[0]).toBe(15)
    expect(hourly.values.at(-1)).toBe(5)
  })
})
