<template>
  <div class="status-panel">
    <!-- 状态徽章 -->
    <div
      class="state-badge"
      :style="{ '--badge-bg': stateColor + '33', '--badge-color': stateColor }"
    >
      <span class="badge-text">{{ stateLabel }}</span>
      <span
        v-if="status.state !== 'idle'"
        class="badge-dot"
        :style="{ background: stateColor }"
      ></span>
    </div>

    <!-- 计时器 -->
    <div class="timer-section">
      <div v-if="loading" class="skeleton skeleton-timer"></div>
      <template v-else>
        <div class="timer-value">{{ formattedTime }}</div>
        <div class="timer-label">{{ timerSubLabel }}</div>
      </template>
    </div>

    <!-- 信息网格 -->
    <div class="info-grid">
      <div v-if="loading" v-for="i in 3" :key="i" class="info-item">
        <div class="skeleton skeleton-label"></div>
        <div class="skeleton skeleton-value"></div>
      </div>
      <template v-else>
        <div class="info-item">
          <div class="info-label">环境光照</div>
          <div class="info-value" :class="{ dim: isLightDim && !dataStale, stale: dataStale }">
            {{ dataStale ? '--' : status.lightLux }} lux
          </div>
        </div>
        <div class="info-item">
          <div class="info-label">人体在位</div>
          <div class="info-value" :class="{ danger: !status.personPresent && !dataStale, stale: dataStale }">
            {{ dataStale ? '--' : (status.personPresent ? '在位' : '离开') }}
          </div>
        </div>
        <div class="info-item">
          <div class="info-label">坐姿状态</div>
          <div class="info-value" :class="{ warn: status.headDown && !dataStale, stale: dataStale }">
            {{ dataStale ? '--' : (status.headDown ? '低头' : '正常') }}
          </div>
        </div>
      </template>
    </div>

    <!-- 操作按钮 -->
    <div class="actions">
      <button
        v-if="status.state === 'idle' || status.state === 'away'"
        class="btn btn-primary"
        @click="handleStart"
        :disabled="loadingAction"
      >
        <span v-if="loadingAction" class="spinner"></span>
        <span v-else>开始学习</span>
      </button>
      <template v-else>
        <button class="btn btn-secondary" @click="handleRelax" :disabled="loadingAction">
          放松一下
        </button>
        <button class="btn btn-danger" @click="handleEnd" :disabled="loadingAction">
          <span v-if="loadingAction" class="spinner"></span>
          <span v-else>结束学习</span>
        </button>
      </template>
    </div>

    <!-- 系统提示 -->
    <div v-if="suggestion" class="suggestion" :class="suggestionType">
      <span v-if="suggestionType === 'success'" class="suggestion-icon">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M5 13l4 4L19 7"></path></svg>
      </span>
      <span v-if="suggestionType === 'error'" class="suggestion-icon">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M18 6L6 18M6 6l12 12"></path></svg>
      </span>
      <span class="suggestion-text">{{ suggestion }}</span>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { getStudyStatus, startStudy, endStudy } from '../api/index.js'

const status = ref({
  state: 'idle',
  durationSec: 0,
  lightLux: 0,
  personPresent: false,
  headDown: false,
})

const suggestion = ref('')
const suggestionType = ref('info')
const loading = ref(true)
const loadingAction = ref(false)
const dataStale = ref(false)

let pollTimer = null
let localTimer = null
let lastDataTime = 0

// 7 种状态配置（与设计规范一致）
const STATE_CONFIG = {
  idle: { label: '待机中', color: 'var(--color-state-idle)' },
  focus: { label: '专注学习中', color: 'var(--color-state-focus)' },
  night: { label: '夜间模式', color: 'var(--color-state-night)' },
  relax: { label: '放松休息', color: 'var(--color-state-relax)' },
  posture_warn: { label: '坐姿提醒', color: 'var(--color-state-posture)' },
  away: { label: '离座节能', color: 'var(--color-state-away)' },
  rest_remind: { label: '建议休息', color: 'var(--color-state-rest)' },
}

const stateLabel = computed(() => {
  return STATE_CONFIG[status.value.state]?.label || status.value.state
})

const stateColor = computed(() => {
  return STATE_CONFIG[status.value.state]?.color || 'var(--color-text-2)'
})

const isLightDim = computed(() => status.value.lightLux > 0 && status.value.lightLux < 300)

const formattedTime = computed(() => {
  const total = status.value.durationSec
  const h = Math.floor(total / 3600)
  const m = Math.floor((total % 3600) / 60)
  const s = total % 60
  if (h > 0) {
    return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
  }
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
})

const timerSubLabel = computed(() => {
  const mins = Math.floor(status.value.durationSec / 60)
  if (mins === 0) return '准备就绪'
  if (mins < 60) return `已学习 ${mins} 分钟`
  const h = Math.floor(mins / 60)
  const m = mins % 60
  return `已学习 ${h} 小时 ${m} 分钟`
})

// 轮询获取最新状态
async function poll() {
  try {
    const data = await getStudyStatus()
    status.value = {
      state: data.state || data.studyState || 'idle',
      durationSec: data.durationSec ?? data.duration ?? data.studyDuration ?? 0,
      lightLux: data.lightLux ?? data.ambientLight ?? 0,
      personPresent: data.personPresent !== undefined ? data.personPresent : data.userPresent !== false,
      headDown: data.headDown || false,
    }
    lastDataTime = Date.now()
    dataStale.value = false
    loading.value = false
  } catch {
    if (Date.now() - lastDataTime > 30000) {
      dataStale.value = true
    }
    // 只在首次加载失败时保持loading
    if (status.value.state === 'idle' && status.value.durationSec === 0) {
      // 保留已有数据不覆盖
    }
  }
}

// 前端自增计时
function tickLocalTimer() {
  if (status.value.state !== 'idle' && status.value.state !== 'away') {
    status.value.durationSec++
  }
}

function showSuggestion(text, type = 'info') {
  suggestion.value = text
  suggestionType.value = type
  setTimeout(() => {
    if (suggestion.value === text) {
      suggestion.value = ''
    }
  }, 5000)
}

async function handleStart() {
  loadingAction.value = true
  try {
    await startStudy()
    status.value.durationSec = 0
    status.value.state = 'focus'
    showSuggestion('已进入专注学习模式，加油！', 'success')
  } catch {
    showSuggestion('启动失败，请检查设备连接', 'error')
  }
  loadingAction.value = false
}

async function handleEnd() {
  loadingAction.value = true
  try {
    await endStudy()
    const totalMin = Math.floor(status.value.durationSec / 60)
    status.value.state = 'idle'
    status.value.durationSec = 0
    showSuggestion(`学习结束，共 ${totalMin} 分钟，辛苦了！`, 'success')
  } catch {
    showSuggestion('结束失败，请重试', 'error')
  }
  loadingAction.value = false
}

function handleRelax() {
  status.value.state = 'relax'
  showSuggestion('休息一下吧，灯光已切换为暖色放松模式', 'info')
}

onMounted(() => {
  poll()
  pollTimer = setInterval(poll, 3000)
  localTimer = setInterval(tickLocalTimer, 1000)
})

onUnmounted(() => {
  clearInterval(pollTimer)
  clearInterval(localTimer)
})
</script>

<style scoped>
.status-panel {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding-top: var(--space-6);
}

/* ========== 骨架屏 ========== */
.skeleton {
  background: var(--color-surface-3);
  border-radius: var(--radius-sm);
  animation: skeleton-pulse 1.5s ease-in-out infinite;
}

.skeleton-timer {
  width: 200px;
  height: 40px;
  margin-bottom: var(--space-2);
}

.skeleton-label {
  width: 60%;
  height: 14px;
  margin: 0 auto var(--space-2);
}

.skeleton-value {
  width: 80%;
  height: 20px;
  margin: 0 auto;
}

/* ========== 状态徽章 ========== */
.state-badge {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
  padding: var(--space-2) var(--space-5);
  background: var(--badge-bg);
  border-radius: var(--radius-full);
  margin-bottom: var(--space-6);
  box-shadow: 0 0 20px var(--badge-bg);
}

.badge-text {
  font-size: var(--text-sm);
  color: var(--badge-color);
  font-weight: 600;
  letter-spacing: 0.5px;
}

.badge-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  animation: pulse-dot 2s ease-in-out infinite;
}

/* ========== 计时器 ========== */
.timer-section {
  text-align: center;
  margin-bottom: var(--space-8);
}

.timer-value {
  font-size: var(--text-2xl);
  font-weight: 700;
  color: var(--color-text-1);
  font-variant-numeric: tabular-nums;
  letter-spacing: 3px;
  margin-bottom: var(--space-2);
  line-height: 1.2;
  text-shadow: 0 0 30px hsl(215 90% 60% / 0.15);
}

.timer-label {
  font-size: var(--text-sm);
  color: var(--color-text-2);
  letter-spacing: 0.3px;
}

/* ========== 信息网格 ========== */
.info-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: var(--space-3);
  width: 100%;
  margin-bottom: var(--space-6);
}

.info-item {
  background: var(--color-surface-2);
  border-radius: var(--radius-md);
  padding: var(--space-3) var(--space-2);
  text-align: center;
  box-shadow: var(--shadow-sm);
  transition: all 0.2s ease;
  border: 1px solid transparent;
}

.info-item:hover {
  background: var(--color-surface-3);
  border-color: var(--color-surface-4);
  transform: translateY(-1px);
  box-shadow: var(--shadow-hover);
}

.info-label {
  font-size: var(--text-xs);
  color: var(--color-text-2);
  margin-bottom: var(--space-1);
  letter-spacing: 0.5px;
}

.info-value {
  font-size: var(--text-base);
  font-weight: 600;
  color: var(--color-text-1);
  font-variant-numeric: tabular-nums;
}

.info-value.dim {
  color: var(--color-warning);
}

.info-value.danger {
  color: var(--color-danger);
}

.info-value.warn {
  color: var(--color-warning);
}

.info-value.stale {
  color: var(--color-text-3);
}

/* ========== 操作按钮 ========== */
.actions {
  display: flex;
  gap: var(--space-3);
  width: 100%;
  margin-bottom: var(--space-4);
}

.btn {
  flex: 1;
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-md);
  font-size: var(--text-base);
  font-weight: 500;
  border: none;
  cursor: pointer;
  transition: all 0.15s ease;
  min-height: 48px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: var(--space-2);
}

.btn:hover:not(:disabled) {
  filter: brightness(1.1);
}

.btn:active:not(:disabled) {
  transform: scale(0.97);
}

.btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.btn-primary {
  background: var(--color-accent);
  color: #fff;
}

.btn-secondary {
  background: transparent;
  border: 1px solid var(--color-surface-4);
  color: var(--color-text-2);
}

.btn-secondary:hover:not(:disabled) {
  background: var(--color-surface-2);
  color: var(--color-text-1);
}

.btn-danger {
  background: hsl(0 75% 55% / 0.15);
  color: var(--color-danger);
}

.btn-danger:hover:not(:disabled) {
  background: hsl(0 75% 55% / 0.25);
}

.spinner {
  width: 16px;
  height: 16px;
  border: 2px solid currentColor;
  border-top-color: transparent;
  border-radius: 50%;
  animation: spin 0.8s linear infinite;
}

/* ========== 建议提示 ========== */
.suggestion {
  width: 100%;
  padding: var(--space-3) var(--space-4);
  background: var(--color-surface-2);
  border-radius: var(--radius-md);
  font-size: var(--text-sm);
  line-height: 1.6;
  display: flex;
  align-items: flex-start;
  gap: var(--space-2);
}

.suggestion-icon {
  flex-shrink: 0;
  margin-top: 2px;
}

.suggestion.success {
  color: var(--color-success);
}

.suggestion.error {
  color: var(--color-danger);
}

.suggestion.info {
  color: var(--color-text-2);
}

.suggestion-text {
  flex: 1;
}
</style>