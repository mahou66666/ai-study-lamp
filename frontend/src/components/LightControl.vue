<template>
  <div class="light-control">
    <!-- 错误提示 -->
    <div v-if="errorMsg" class="error-banner">
      {{ errorMsg }}
    </div>
    <div v-if="persistentError" class="error-banner persistent">
      {{ persistentError }}
    </div>

    <!-- 灯光预览圆盘 -->
    <div class="preview-section">
      <div class="light-preview" :style="previewStyle">
        <div class="glow-ring" :style="glowStyle"></div>
      </div>
      <div class="preview-label">
        <span>当前模式: {{ currentModeLabel }}</span>
        <span class="preview-brightness">亮度 {{ brightness }} / 255</span>
      </div>
    </div>

    <!-- 模式选择 -->
    <section class="section">
      <h2 class="section-title">灯光模式</h2>
      <div class="mode-grid">
        <button
          v-for="m in modes"
          :key="m.key"
          class="mode-btn"
          :class="{ active: m.key === currentMode }"
          @click="switchMode(m.key)"
        >
          <span class="mode-icon">
            <svg v-if="m.key === 'focus_white'" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="5"></circle><path d="M12 1v2M12 21v2M4.22 4.22l1.42 1.42M18.36 18.36l1.42 1.42M1 12h2M21 12h2M4.22 19.78l1.42-1.42M18.36 5.64l1.42-1.42"></path></svg>
            <svg v-if="m.key === 'night_warm'" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path></svg>
            <svg v-if="m.key === 'eye_care'" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7z"></path><circle cx="12" cy="12" r="3"></circle></svg>
            <svg v-if="m.key === 'relax_breath'" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 22c5.523 0 10-4.477 10-10S17.523 2 12 2 2 6.477 2 12s4.477 10 10 10z"></path><path d="M8 12h8"></path></svg>
            <svg v-if="m.key === 'alert_blink'" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9M13.73 21a2 2 0 0 1-3.46 0"></path></svg>
            <svg v-if="m.key === 'eco_dim'" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18h6M10 22h4M14 2a7 7 0 0 0-4 12.7V17h8v-2.3A7 7 0 0 0 14 2z"></path></svg>
          </span>
          <span class="mode-name">{{ m.label }}</span>
          <span class="mode-bar" :style="{ width: (m.brightness / 255) * 100 + '%' }"></span>
        </button>
      </div>
    </section>

    <!-- 亮度调节 -->
    <section class="section">
      <h2 class="section-title">亮度调节</h2>
      <div class="brightness-row">
        <input
          type="range"
          min="0"
          max="255"
          :value="brightness"
          @input="onBrightnessInput"
          class="brightness-slider"
          :style="{ background: `linear-gradient(to right, var(--color-accent) ${(brightness / 255) * 100}%, var(--color-surface-4) ${(brightness / 255) * 100}%)` }"
        />
        <span class="brightness-value">{{ brightness }}</span>
      </div>
    </section>

    <!-- 颜色选择 -->
    <section class="section">
      <h2 class="section-title">颜色选择</h2>
      <div class="color-row">
        <button
          v-for="c in colorOptions"
          :key="c.key"
          class="color-btn"
          :style="{ background: c.hex }"
          :class="{ active: c.hex === currentColor, light: c.key === 'white' || c.key === 'cool' }"
          @click="switchColor(c.key)"
          :aria-label="c.label"
        ></button>
      </div>
    </section>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted } from 'vue'
import { getLightStatus, controlLight } from '../api/index.js'
import { LIGHT_MODES } from '../contracts.js'

const modes = LIGHT_MODES

const colorOptions = [
  { key: 'white', hex: '#ffffff', label: '白色' },
  { key: 'warm', hex: '#ffaa55', label: '暖黄' },
  { key: 'cool', hex: '#ddeeff', label: '冷白' },
  { key: 'red', hex: '#ff4444', label: '红色' },
  { key: 'green', hex: '#44dd88', label: '绿色' },
  { key: 'blue', hex: '#4488ff', label: '蓝色' },
]

const currentMode = ref('focus_white')
const currentColor = ref('#ffffff')
const brightness = ref(180)
const errorMsg = ref('')
const persistentError = ref('')
const failCount = ref(0)
const debounceTimer = ref(null)
const previousState = ref({
  mode: 'focus_white',
  color: '#ffffff',
  brightness: 180,
  effect: 'stable',
})

const currentModeLabel = computed(() => {
  const found = modes.find((m) => m.key === currentMode.value)
  return found ? found.label : currentMode.value
})

const colorHex = computed(() => {
  return currentColor.value
})

const previewStyle = computed(() => ({
  background: colorHex.value,
  opacity: Math.max(brightness.value / 255, 0.15),
}))

const glowStyle = computed(() => ({
  boxShadow: `0 0 40px ${colorHex.value}`,
  opacity: 0.3 + (brightness.value / 255) * 0.4,
}))

async function sendControl(params) {
  const payload = {
    ...params,
    source: 'manual',
    reason: '前端手动控制',
  }
  try {
    await controlLight(payload)
    failCount.value = 0
    persistentError.value = ''
    errorMsg.value = ''
    // Save as previous state on success
    previousState.value = { ...params }
  } catch {
    failCount.value++
    if (failCount.value >= 3) {
      persistentError.value = '设备可能已断开，请检查硬件连接'
    } else {
      errorMsg.value = '灯光控制指令发送失败，请检查设备连接'
      setTimeout(() => { errorMsg.value = '' }, 3000)
    }
    // Rollback
    currentMode.value = previousState.value.mode
    currentColor.value = previousState.value.color
    brightness.value = previousState.value.brightness
  }
}

async function switchMode(modeKey) {
  const found = modes.find((m) => m.key === modeKey)
  if (!found || found.key === currentMode.value) return
  currentMode.value = modeKey
  currentColor.value = found.color
  brightness.value = found.brightness
  await sendControl({
    mode: modeKey,
    color: found.color,
    brightness: found.brightness,
    effect: found.effect,
  })
}

function onBrightnessInput(e) {
  const val = parseInt(e.target.value, 10)
  brightness.value = val
  if (debounceTimer.value) clearTimeout(debounceTimer.value)
  debounceTimer.value = setTimeout(() => {
    const mode = modes.find((item) => item.key === currentMode.value)
    sendControl({
      mode: currentMode.value,
      color: currentColor.value,
      brightness: val,
      effect: mode?.effect || 'stable',
    })
  }, 300)
}

async function switchColor(colorKey) {
  const selected = colorOptions.find((item) => item.key === colorKey)
  if (!selected || selected.hex === currentColor.value) return
  currentColor.value = selected.hex
  const mode = modes.find((item) => item.key === currentMode.value)
  await sendControl({
    mode: currentMode.value,
    color: selected.hex,
    brightness: brightness.value,
    effect: mode?.effect || 'stable',
  })
}

onMounted(async () => {
  try {
    const status = await getLightStatus()
    currentMode.value = status.mode || 'focus_white'
    currentColor.value = status.color || '#ffffff'
    brightness.value = status.brightness ?? 180
    previousState.value = {
      mode: currentMode.value,
      color: currentColor.value,
      brightness: brightness.value,
      effect: status.effect || 'stable',
    }
  } catch {
    // 使用默认值
  }
})

onUnmounted(() => {
  if (debounceTimer.value) clearTimeout(debounceTimer.value)
})
</script>

<style scoped>
.light-control {
  padding-bottom: var(--space-4);
}

/* 错误提示 */
.error-banner {
  padding: var(--space-3) var(--space-4);
  background: hsl(0 75% 55% / 0.15);
  color: var(--color-danger);
  border-radius: var(--radius-md);
  font-size: var(--text-sm);
  text-align: center;
  margin-bottom: var(--space-3);
  animation: fadeIn 0.2s ease;
}

.error-banner.persistent {
  background: hsl(0 75% 55% / 0.25);
  font-weight: 500;
}

@keyframes fadeIn {
  from { opacity: 0; transform: translateY(-4px); }
  to { opacity: 1; transform: translateY(0); }
}

/* 预览区域 */
.preview-section {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: var(--space-6) 0;
}

.light-preview {
  width: 120px;
  height: 120px;
  border-radius: 50%;
  position: relative;
  transition: background 0.5s ease, opacity 0.5s ease;
}

.glow-ring {
  position: absolute;
  top: -20px;
  left: -20px;
  right: -20px;
  bottom: -20px;
  border-radius: 50%;
  transition: box-shadow 0.5s ease, opacity 0.5s ease;
  pointer-events: none;
}

.preview-label {
  margin-top: var(--space-4);
  text-align: center;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.preview-label span:first-child {
  font-size: var(--text-base);
  color: var(--color-text-1);
  font-weight: 500;
}

.preview-brightness {
  font-size: var(--text-xs);
  color: var(--color-text-2);
  font-variant-numeric: tabular-nums;
}

/* 区块 */
.section {
  margin-bottom: var(--space-6);
}

.section-title {
  font-size: var(--text-sm);
  color: var(--color-text-2);
  margin-bottom: var(--space-3);
  font-weight: 500;
}

/* 模式网格 */
.mode-grid {
  display: grid;
  grid-template-columns: 1fr 1fr 1fr;
  gap: var(--space-2);
}

.mode-btn {
  display: flex;
  flex-direction: column;
  align-items: center;
  padding: var(--space-3) var(--space-2);
  background: var(--color-surface-2);
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  cursor: pointer;
  text-align: center;
  transition: all 0.15s ease;
  gap: var(--space-1);
  min-height: 72px;
}

.mode-btn:hover {
  background: var(--color-surface-3);
}

.mode-btn:active {
  transform: scale(0.97);
}

.mode-btn.active {
  border-color: var(--color-accent);
  background: var(--color-accent-muted);
}

.mode-icon {
  color: var(--color-text-2);
  width: 20px;
  height: 20px;
  display: flex;
  align-items: center;
  justify-content: center;
}

.mode-btn.active .mode-icon {
  color: var(--color-accent);
}

.mode-name {
  font-size: var(--text-xs);
  color: var(--color-text-1);
  font-weight: 500;
}

.mode-bar {
  height: 2px;
  background: var(--color-accent);
  border-radius: 1px;
  max-width: 100%;
  transition: width 0.3s ease;
}

.mode-btn:not(.active) .mode-bar {
  background: var(--color-surface-4);
}

/* 亮度滑块 */
.brightness-row {
  display: flex;
  align-items: center;
  gap: var(--space-3);
}

.brightness-slider {
  flex: 1;
  -webkit-appearance: none;
  appearance: none;
  width: 100%;
  height: 4px;
  border-radius: var(--radius-full);
  outline: none;
  cursor: pointer;
  transition: background 0.15s ease;
}

.brightness-slider::-webkit-slider-thumb {
  -webkit-appearance: none;
  appearance: none;
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: #fff;
  border: none;
  cursor: pointer;
  box-shadow: 0 1px 4px rgba(0 0 0 / 0.3);
  transition: transform 0.15s ease;
}

.brightness-slider::-webkit-slider-thumb:hover {
  transform: scale(1.1);
}

.brightness-slider::-moz-range-thumb {
  width: 18px;
  height: 18px;
  border-radius: 50%;
  background: #fff;
  border: none;
  cursor: pointer;
  box-shadow: 0 1px 4px rgba(0 0 0 / 0.3);
}

.brightness-value {
  font-size: var(--text-base);
  color: var(--color-text-1);
  font-variant-numeric: tabular-nums;
  min-width: 28px;
  text-align: right;
}

/* 颜色选择 */
.color-row {
  display: flex;
  gap: var(--space-4);
  justify-content: center;
}

.color-btn {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  border: 2px solid transparent;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: all 0.15s ease;
  position: relative;
}

.color-btn:hover {
  transform: scale(1.1);
}

.color-btn.active {
  outline: 2px solid #fff;
  outline-offset: 3px;
}

.color-btn.light.active {
  outline-color: var(--color-text-3);
}
</style>
