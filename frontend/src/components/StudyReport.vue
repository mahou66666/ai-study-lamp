<template>
  <div class="study-report">
    <h2>今日学习报告</h2>

    <div class="stats-grid">
      <div class="stat-card">
        <div class="stat-value">{{ report.totalDuration }}<span class="stat-unit"> 分钟</span></div>
        <div class="stat-label">学习时长</div>
      </div>
      <div class="stat-card">
        <div class="stat-value">{{ report.sessionCount }}<span class="stat-unit"> 次</span></div>
        <div class="stat-label">学习次数</div>
      </div>
      <div class="stat-card">
        <div class="stat-value">{{ report.headDownAlerts }}<span class="stat-unit"> 次</span></div>
        <div class="stat-label">低头提醒</div>
      </div>
      <div class="stat-card">
        <div class="stat-value">{{ report.lowLightEvents }}<span class="stat-unit"> 次</span></div>
        <div class="stat-label">环境偏暗</div>
      </div>
    </div>

    <div class="chart-section" v-if="habits">
      <h3>本周学习趋势</h3>
      <div ref="weeklyChart" class="chart"></div>
    </div>

    <div class="chart-section" v-if="habits">
      <h3>学习时段分布</h3>
      <div ref="hourChart" class="chart"></div>
    </div>

    <div v-if="report.adviceSummary?.length" class="advice-section">
      <h3>AI 建议回顾</h3>
      <ul>
        <li v-for="(a, i) in report.adviceSummary" :key="i">{{ a }}</li>
      </ul>
    </div>

    <div v-if="offlineNote" class="offline-banner">
      {{ offlineNote }}
    </div>
  </div>
</template>

<script setup>
import { ref, onMounted, nextTick } from 'vue'
import * as echarts from 'echarts'
import { getTodayReport, getHabitProfile } from '../api/index.js'

const report = ref({
  totalDuration: 0,
  sessionCount: 0,
  headDownAlerts: 0,
  lowLightEvents: 0,
  awayEvents: 0,
  restReminders: 0,
  adviceSummary: [],
})

const habits = ref(null)
const offlineNote = ref('')
const weeklyChart = ref(null)
const hourChart = ref(null)

onMounted(async () => {
  try {
    report.value = await getTodayReport()
  } catch {
    offlineNote.value = '部分数据来自离线缓存，数据可能有延迟'
  }

  try {
    habits.value = await getHabitProfile()
    await nextTick()
    renderCharts()
  } catch {
    // habits not available
  }
})

function renderCharts() {
  if (weeklyChart.value && habits.value) {
    const chart = echarts.init(weeklyChart.value)
    chart.setOption({
      tooltip: { trigger: 'axis' },
      grid: { left: 40, right: 10, top: 10, bottom: 30 },
      xAxis: {
        type: 'category',
        data: habits.value.dailyDuration.map(d => d.date),
        axisLabel: { color: '#94a3b8', fontSize: 11 },
      },
      yAxis: {
        type: 'value',
        name: '分钟',
        axisLabel: { color: '#94a3b8' },
      },
      series: [{
        type: 'bar',
        data: habits.value.dailyDuration.map(d => d.duration),
        itemStyle: { color: '#3b82f6', borderRadius: [4, 4, 0, 0] },
      }],
    })
  }

  if (hourChart.value && habits.value) {
    const chart = echarts.init(hourChart.value)
    const hours = Object.keys(habits.value.hourDistribution)
    const values = Object.values(habits.value.hourDistribution)
    chart.setOption({
      tooltip: { trigger: 'axis' },
      grid: { left: 40, right: 10, top: 10, bottom: 30 },
      xAxis: {
        type: 'category',
        data: hours,
        axisLabel: { color: '#94a3b8', fontSize: 10, rotate: 45 },
      },
      yAxis: {
        type: 'value',
        name: '分钟',
        axisLabel: { color: '#94a3b8' },
      },
      series: [{
        type: 'bar',
        data: values,
        itemStyle: { color: '#8b5cf6', borderRadius: [4, 4, 0, 0] },
      }],
    })
  }
}
</script>

<style scoped>
.study-report h2 {
  font-size: 18px;
  margin-bottom: 16px;
}

.stats-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
  margin-bottom: 24px;
}

.stat-card {
  background: #1e293b;
  border-radius: 12px;
  padding: 16px;
  text-align: center;
}

.stat-value {
  font-size: 28px;
  font-weight: 700;
}

.stat-unit {
  font-size: 14px;
  color: #64748b;
  font-weight: 400;
}

.stat-label {
  font-size: 13px;
  color: #64748b;
  margin-top: 4px;
}

.chart-section {
  margin-bottom: 24px;
}

.chart-section h3 {
  font-size: 15px;
  margin-bottom: 12px;
  color: #94a3b8;
}

.chart {
  width: 100%;
  height: 200px;
}

.advice-section {
  margin-bottom: 20px;
}

.advice-section h3 {
  font-size: 15px;
  margin-bottom: 8px;
  color: #94a3b8;
}

.advice-section ul {
  list-style: none;
}

.advice-section li {
  background: #1e293b;
  border-radius: 8px;
  padding: 10px 14px;
  margin-bottom: 8px;
  font-size: 14px;
  line-height: 1.5;
  color: #94a3b8;
}

.offline-banner {
  background: #5f3a1e;
  color: #fcd34d;
  padding: 10px 14px;
  border-radius: 8px;
  font-size: 13px;
}
</style>
