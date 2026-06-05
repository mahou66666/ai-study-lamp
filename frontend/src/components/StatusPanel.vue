<template>
  <div class="status-panel">
    <div class="state-badge" :class="stateClass">{{ stateLabel }}</div>

    <div class="timer">{{ formattedTime }}</div>
    <div class="timer-label">学习时长</div>

    <div class="info-grid">
      <div class="info-item">
        <span class="info-icon">☀</span>
        <span class="info-label">光照</span>
        <span class="info-value">{{ status.ambientLight }} lux</span>
      </div>
      <div class="info-item">
        <span class="info-icon">👤</span>
        <span class="info-label">在座</span>
        <span class="info-value">{{ status.userPresent ? '是' : '否' }}</span>
      </div>
      <div class="info-item">
        <span class="info-icon">📱</span>
        <span class="info-label">低头提醒</span>
        <span class="info-value">{{ status.headDownAlert ? '已触发' : '正常' }}</span>
      </div>
    </div>

    <div class="actions">
      <button
        v-if="!studying"
        class="btn btn-primary"
        @click="handleStart"
        :disabled="loading"
      >
        开始学习
      </button>
      <template v-else>
        <button class="btn btn-secondary" @click="handleRelax">
          放松一下
        </button>
        <button class="btn btn-danger" @click="handleEnd">
          结束学习
        </button>
      </template>
    </div>

    <div v-if="suggestion" class="suggestion">
      <p>{{ suggestion }}</p>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { getStudyStatus, startStudy, endStudy } from '../api/index.js'

const STUDY_STATES = {
  idle: '空闲',
  focus: '专注学习',
  night: '夜间低打扰',
  relax: '放松模式',
  remind: '提醒模式',
  away: '离座节能',
  rest: '休息模式',
}

const status = ref({
  studyState: 'idle',
  studyDuration: 0,
  ambientLight: 0,
  userPresent: false,
  headDownAlert: false,
})

const suggestion = ref('')
const loading = ref(false)
let pollTimer = null

const studying = computed(() =>
  status.value.studyState !== 'idle' && status.value.studyState !== 'away'
)

const stateLabel = computed(() =>
  STUDY_STATES[status.value.studyState] || status.value.studyState
)

const stateClass = computed(() => status.value.studyState)

const formattedTime = computed(() => {
  const mins = status.value.studyDuration
  const h = Math.floor(mins / 60)
  const m = mins % 60
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}`
})

async function poll() {
  try {
    const data = await getStudyStatus()
    status.value = data
  } catch {
    // silently ignore poll errors
  }
}

async function handleStart() {
  loading.value = true
  try {
    await startStudy()
    suggestion.value = '已进入专注学习模式，加油！'
  } catch (e) {
    suggestion.value = '启动失败，请重试'
  }
  loading.value = false
}

async function handleEnd() {
  loading.value = true
  try {
    await endStudy()
    suggestion.value = '学习结束，辛苦了！'
    status.value.studyState = 'idle'
  } catch (e) {
    suggestion.value = '结束失败，请重试'
  }
  loading.value = false
}

async function handleRelax() {
  suggestion.value = '休息一下吧，灯光已调为暖色放松模式。'
}

onMounted(() => {
  poll()
  pollTimer = setInterval(poll, 3000)
})

onUnmounted(() => {
  clearInterval(pollTimer)
})
</script>

<style scoped>
.status-panel {
  text-align: center;
}

.state-badge {
  display: inline-block;
  padding: 6px 20px;
  border-radius: 20px;
  font-size: 14px;
  margin-bottom: 16px;
}

.state-badge.focus { background: #1e3a5f; color: #93c5fd; }
.state-badge.night { background: #1e1e3f; color: #a5b4fc; }
.state-badge.relax { background: #3f1e1e; color: #fca5a5; }
.state-badge.remind { background: #5f3a1e; color: #fcd34d; }
.state-badge.away { background: #1e3f2e; color: #6ee7b7; }
.state-badge.rest { background: #3f1e3f; color: #c4b5fd; }
.state-badge.idle { background: #1e293b; color: #64748b; }

.timer {
  font-size: 56px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  margin: 12px 0 4px;
}

.timer-label {
  color: #64748b;
  font-size: 14px;
  margin-bottom: 20px;
}

.info-grid {
  display: flex;
  gap: 12px;
  margin-bottom: 24px;
}

.info-item {
  flex: 1;
  background: #1e293b;
  border-radius: 12px;
  padding: 12px 8px;
}

.info-icon {
  font-size: 20px;
  display: block;
  margin-bottom: 4px;
}

.info-label {
  font-size: 11px;
  color: #64748b;
  display: block;
}

.info-value {
  font-size: 13px;
  font-weight: 600;
  margin-top: 2px;
}

.actions {
  display: flex;
  gap: 12px;
  justify-content: center;
  margin-bottom: 20px;
}

.btn {
  padding: 12px 24px;
  border: none;
  border-radius: 10px;
  font-size: 15px;
  cursor: pointer;
  transition: opacity 0.2s;
}

.btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.btn-primary {
  background: #3b82f6;
  color: white;
  width: 100%;
}

.btn-secondary {
  background: #334155;
  color: #e2e8f0;
  flex: 1;
}

.btn-danger {
  background: #7f1d1d;
  color: #fca5a5;
  flex: 1;
}

.suggestion {
  background: #1e293b;
  border-radius: 12px;
  padding: 16px;
  text-align: left;
}

.suggestion p {
  font-size: 14px;
  line-height: 1.6;
  color: #94a3b8;
}
</style>
