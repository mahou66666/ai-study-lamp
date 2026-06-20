<template>
  <div class="study-report">
    <!-- 今日概览 -->
    <section class="section">
      <h2 class="section-title">今日概览</h2>
      <div v-if="loading" class="stats-grid">
        <div v-for="i in 4" :key="i" class="stat-card">
          <div class="skeleton skeleton-label"></div>
          <div class="skeleton skeleton-value-small"></div>
        </div>
      </div>
      <div v-else class="stats-grid">
        <div class="stat-card">
          <div class="stat-label">学习时长</div>
          <div class="stat-value">
            <span class="stat-num">{{ hours > 0 ? hours + 'h' : '' }}{{ minutes }}m</span>
          </div>
        </div>
        <div class="stat-card">
          <div class="stat-label">学习次数</div>
          <div class="stat-value">
            <span class="stat-num">{{ report.sessionCount || 0 }}</span>
            <span class="stat-unit">次</span>
          </div>
        </div>
        <div class="stat-card" :class="{ warn: report.headDownCount > 0 }">
          <div class="stat-label">坐姿提醒</div>
          <div class="stat-value">
            <span class="stat-num" :class="{ zero: report.headDownCount === 0 }">
              {{ report.headDownCount > 0 ? report.headDownCount : '无' }}
            </span>
            <span v-if="report.headDownCount > 0" class="stat-unit">次</span>
          </div>
        </div>
        <div class="stat-card" :class="{ warn: report.lowLightCount > 0 }">
          <div class="stat-label">光线不足</div>
          <div class="stat-value">
            <span class="stat-num" :class="{ zero: report.lowLightCount === 0 }">
              {{ report.lowLightCount > 0 ? report.lowLightCount : '无' }}
            </span>
            <span v-if="report.lowLightCount > 0" class="stat-unit">次</span>
          </div>
        </div>
      </div>
    </section>

    <!-- 本周学习趋势 -->
    <section class="section">
      <h2 class="section-title">每周学习趋势</h2>
      <div class="chart-container">
        <div ref="weeklyChart" class="chart"></div>
        <div v-if="loading && !hasWeeklyData" class="chart-status">加载中...</div>
        <div v-if="!loading && !hasWeeklyData" class="chart-status chart-empty">
          <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="var(--color-surface-4)" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
            <rect x="3" y="12" width="4" height="9"></rect>
            <rect x="10" y="7" width="4" height="14"></rect>
            <rect x="17" y="3" width="4" height="18"></rect>
          </svg>
          <p>开始学习后这里会出现你的数据</p>
        </div>
      </div>
    </section>

    <!-- 学习时段分布 -->
    <section class="section">
      <h2 class="section-title">学习时段分布</h2>
      <div class="chart-container">
        <div ref="hourChart" class="chart"></div>
        <div v-if="loading && !hasHourData" class="chart-status">加载中...</div>
        <div v-if="!loading && !hasHourData" class="chart-status chart-empty">
          <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="var(--color-surface-4)" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
            <rect x="3" y="12" width="4" height="9"></rect>
            <rect x="10" y="7" width="4" height="14"></rect>
            <rect x="17" y="3" width="4" height="18"></rect>
          </svg>
          <p>开始学习后这里会出现你的数据</p>
        </div>
      </div>
    </section>

    <!-- 建议回顾 -->
    <section v-if="report.suggestions && report.suggestions.length > 0" class="section">
      <h2 class="section-title">学习建议回顾</h2>
      <div class="suggestion-list">
        <div v-for="(s, idx) in report.suggestions" :key="idx" class="suggestion-item">
          <span class="suggestion-tag" :class="s.source === 'ai' ? 'tag-ai' : 'tag-system'">
            {{ s.source === 'ai' ? 'AI 建议' : '系统提示' }}
          </span>
          <div class="suggestion-content">
            <p class="suggestion-title">{{ s.title || s.text || s }}</p>
            <p v-if="s.detail" class="suggestion-detail">{{ s.detail }}</p>
          </div>
        </div>
      </div>
    </section>

    <!-- API 失败提示 -->
    <div v-if="offlineNote && !loading" class="offline-banner">
      {{ offlineNote }}
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, nextTick } from 'vue'
import * as echarts from 'echarts'
import { getTodayReport, getHabitProfile } from '../api/index.js'

const report = ref({
  totalDurationMin: 0,
  sessionCount: 0,
  headDownCount: 0,
  lowLightCount: 0,
  suggestions: [],
})

const habits = ref(null)
const loading = ref(true)
const offlineNote = ref('')
const weeklyChart = ref(null)
const hourChart = ref(null)

let weeklyChartInstance = null
let hourChartInstance = null

const hours = computed(() => Math.floor((report.value.totalDurationMin || 0) / 60))
const minutes = computed(() => (report.value.totalDurationMin || 0) % 60)

const hasWeeklyData = computed(() => {
  if (!habits.value) return false
  const daily = habits.value.dailyDuration || habits.value.daily || []
  return daily.some((d) => (d.duration || d.value || 0) > 0)
})

const hasHourData = computed(() => {
  if (!habits.value) return false
  const dist = habits.value.hourDistribution || habits.value.hourly || {}
  const values = Object.values(dist)
  return values.some((v) => v > 0)
})

function getDailyData() {
  const daily = habits.value?.dailyDuration || habits.value?.daily || []
  const weekdays = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']
  const values = new Array(7).fill(0)
  daily.forEach((d) => {
    // Try to map by date or day index
    const dayStr = d.day || d.date || ''
    const val = d.duration ?? d.value ?? 0
    // If it's a number 0-6, use as index
    if (typeof d.day === 'number' && d.day >= 0 && d.day <= 6) {
      values[d.day] = val
    } else {
      // Try first 7 entries as weekdays
      const idx = daily.indexOf(d)
      if (idx < 7) values[idx] = val
    }
  })
  return { days: weekdays, values }
}

function getHourData() {
  const dist = habits.value?.hourDistribution || habits.value?.hourly || {}
  const labels = []
  const values = []
  for (let h = 7; h <= 23; h++) {
    labels.push(`${h}:00`)
    values.push(dist[h] || 0)
  }
  return { hours: labels, values }
}

function renderWeeklyChart() {
  if (!weeklyChart.value) return
  const { days, values } = getDailyData()

  if (weeklyChartInstance) {
    weeklyChartInstance.dispose()
  }

  weeklyChartInstance = echarts.init(weeklyChart.value)
  weeklyChartInstance.setOption({
    animation: false,
    grid: { top: 16, right: 16, bottom: 24, left: 40 },
    xAxis: {
      type: 'category',
      data: days,
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: { color: '#64748b', fontSize: 11 },
    },
    yAxis: {
      type: 'value',
      name: '分钟',
      nameTextStyle: { color: '#64748b', fontSize: 10 },
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: { color: '#64748b', fontSize: 10 },
      splitLine: { lineStyle: { color: '#334155' } },
    },
    series: [
      {
        type: 'bar',
        data: values,
        itemStyle: { color: 'var(--color-accent)', borderRadius: [0, 0, 0, 0] },
        barWidth: '60%',
        emphasis: { itemStyle: { color: 'var(--color-accent-hover)' } },
      },
    ],
  })
}

function renderHourChart() {
  if (!hourChart.value) return
  const { hours: hourLabels, values } = getHourData()

  if (hourChartInstance) {
    hourChartInstance.dispose()
  }

  hourChartInstance = echarts.init(hourChart.value)
  hourChartInstance.setOption({
    animation: false,
    grid: { top: 16, right: 16, bottom: 24, left: 40 },
    xAxis: {
      type: 'category',
      data: hourLabels,
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: { color: '#64748b', fontSize: 10, rotate: 45 },
    },
    yAxis: {
      type: 'value',
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: { color: '#64748b', fontSize: 10 },
      splitLine: { lineStyle: { color: '#334155' } },
    },
    series: [
      {
        type: 'bar',
        data: values,
        itemStyle: { color: '#8b5cf6', borderRadius: [0, 0, 0, 0] },
        barWidth: '80%',
        emphasis: { itemStyle: { color: '#a78bfa' } },
      },
    ],
  })
}

function handleResize() {
  if (weeklyChartInstance) weeklyChartInstance.resize()
  if (hourChartInstance) hourChartInstance.resize()
}

onMounted(async () => {
  try {
    const today = await getTodayReport()
    report.value = {
      totalDurationMin: today.totalDurationMin ?? today.totalDuration ?? today.duration ?? 0,
      sessionCount: today.sessionCount ?? today.session_count ?? 0,
      headDownCount: today.headDownCount ?? today.headDownAlerts ?? today.head_down_count ?? today.head_down_alerts ?? 0,
      lowLightCount: today.lowLightCount ?? today.lowLightEvents ?? today.low_light_count ?? today.low_light_events ?? 0,
      suggestions: today.suggestions ?? today.adviceSummary ?? [],
    }
  } catch {
    offlineNote.value = '数据暂时无法加载，请检查设备连接'
  }

  try {
    habits.value = await getHabitProfile()
  } catch {
    habits.value = { dailyDuration: [], hourDistribution: {} }
  }

  loading.value = false
  await nextTick()
  renderWeeklyChart()
  renderHourChart()
  window.addEventListener('resize', handleResize)
})

onUnmounted(() => {
  if (weeklyChartInstance) weeklyChartInstance.dispose()
  if (hourChartInstance) hourChartInstance.dispose()
  window.removeEventListener('resize', handleResize)
})
</script>

<style scoped>
.study-report {
  padding-bottom: var(--space-4);
}

.section {
  margin-bottom: var(--space-6);
}

.section-title {
  font-size: var(--text-lg);
  font-weight: 600;
  color: var(--color-text-1);
  margin-bottom: var(--space-3);
}

/* 骨架屏 */
.skeleton {
  background: var(--color-surface-3);
  border-radius: var(--radius-sm);
  animation: skeleton-pulse 1.5s ease-in-out infinite;
}

.skeleton-label {
  width: 60%;
  height: 12px;
  margin-bottom: var(--space-2);
}

.skeleton-value-small {
  width: 40%;
  height: 24px;
}

/* 统计卡片 */
.stats-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: var(--space-3);
}

.stat-card {
  background: var(--color-surface-2);
  border-radius: var(--radius-md);
  padding: var(--space-4);
  transition: background 0.15s ease;
}

.stat-card:hover {
  background: var(--color-surface-3);
}

.stat-label {
  font-size: var(--text-xs);
  color: var(--color-text-2);
  margin-bottom: var(--space-2);
}

.stat-value {
  display: flex;
  align-items: baseline;
  gap: var(--space-1);
}

.stat-num {
  font-size: var(--text-xl);
  font-weight: 700;
  color: var(--color-text-1);
  font-variant-numeric: tabular-nums;
}

.stat-num.zero {
  color: var(--color-success);
  font-size: var(--text-base);
}

.stat-unit {
  font-size: var(--text-xs);
  color: var(--color-text-2);
}

.stat-card.warn .stat-num {
  color: var(--color-warning);
}

/* 图表容器 */
.chart-container {
  position: relative;
  background: var(--color-surface-2);
  border-radius: var(--radius-md);
  padding: var(--space-2);
  min-height: 220px;
}

.chart {
  width: 100%;
  height: 200px;
}

.chart-status {
  position: absolute;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: var(--space-3);
  color: var(--color-text-2);
  font-size: var(--text-sm);
}

.chart-empty {
  color: var(--color-text-3);
}

/* 建议列表 */
.suggestion-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.suggestion-item {
  display: flex;
  gap: var(--space-3);
  background: var(--color-surface-2);
  border-radius: var(--radius-md);
  padding: var(--space-3) var(--space-4);
}

.suggestion-tag {
  flex-shrink: 0;
  padding: 2px 8px;
  border-radius: var(--radius-sm);
  font-size: 10px;
  font-weight: 500;
  height: fit-content;
}

.tag-ai {
  background: var(--color-accent-muted);
  color: var(--color-accent);
}

.tag-system {
  background: hsl(220 10% 25% / 0.5);
  color: var(--color-text-2);
}

.suggestion-content {
  flex: 1;
  min-width: 0;
}

.suggestion-title {
  font-size: var(--text-sm);
  color: var(--color-text-1);
  line-height: 1.5;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.suggestion-detail {
  font-size: var(--text-xs);
  color: var(--color-text-2);
  margin-top: var(--space-1);
  line-height: 1.5;
}

/* 离线提示条 */
.offline-banner {
  padding: var(--space-3) var(--space-4);
  background: hsl(38 90% 55% / 0.15);
  color: var(--color-warning);
  border-radius: var(--radius-md);
  font-size: var(--text-sm);
  text-align: center;
  margin-top: var(--space-4);
}
</style>