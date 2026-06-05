<template>
  <div class="light-control">
    <h2>灯光控制</h2>

    <div class="light-preview" :style="previewStyle">
      <div class="bulb">💡</div>
      <div class="preview-label">{{ current.mode }}</div>
    </div>

    <div class="control-group">
      <label>模式</label>
      <div class="mode-grid">
        <button
          v-for="mode in modes"
          :key="mode.key"
          class="mode-btn"
          :class="{ active: current.mode === mode.key }"
          @click="switchMode(mode.key)"
        >
          {{ mode.label }}
        </button>
      </div>
    </div>

    <div class="control-group">
      <label>亮度: {{ current.brightness }}</label>
      <input
        type="range"
        min="0"
        max="255"
        v-model.number="current.brightness"
        @change="applyBrightness"
        class="brightness-slider"
      />
    </div>

    <div class="control-group">
      <label>颜色</label>
      <div class="color-row">
        <button
          v-for="c in colors"
          :key="c.key"
          class="color-btn"
          :class="{ active: current.color === c.key }"
          :style="{ background: c.hex }"
          @click="switchColor(c.key)"
        />
      </div>
    </div>

    <div v-if="error" class="error">{{ error }}</div>
  </div>
</template>

<script setup>
import { ref, computed } from 'vue'
import { getLightStatus, controlLight } from '../api/index.js'

const modes = [
  { key: 'focus', label: '专注白光' },
  { key: 'night', label: '夜间暖光' },
  { key: 'supplement', label: '护眼补光' },
  { key: 'relax', label: '放松呼吸灯' },
  { key: 'remind', label: '提醒闪烁' },
  { key: 'eco', label: '节能' },
]

const colors = [
  { key: 'white', hex: '#fef3c7' },
  { key: 'warm', hex: '#fcd34d' },
  { key: 'cool', hex: '#e0e7ff' },
  { key: 'red', hex: '#fca5a5' },
  { key: 'green', hex: '#6ee7b7' },
  { key: 'blue', hex: '#93c5fd' },
]

const current = ref({
  mode: 'focus',
  color: 'white',
  brightness: 180,
  effect: 'stable',
})

const error = ref('')

const previewStyle = computed(() => {
  const colorMap = {
    white: '#fef3c7',
    warm: '#fcd34d',
    cool: '#e0e7ff',
    red: '#fca5a5',
    green: '#6ee7b7',
    blue: '#93c5fd',
  }
  const opacity = current.value.brightness / 255
  return {
    background: colorMap[current.value.color] || '#fef3c7',
    opacity: 0.3 + opacity * 0.7,
  }
})

async function switchMode(mode) {
  error.value = ''
  try {
    current.value.mode = mode
    await controlLight({
      mode,
      color: current.value.color,
      brightness: current.value.brightness,
      effect: 'stable',
    })
  } catch {
    error.value = '控制失败，请检查连接'
  }
}

async function applyBrightness() {
  error.value = ''
  try {
    await controlLight({
      mode: current.value.mode,
      color: current.value.color,
      brightness: current.value.brightness,
      effect: 'stable',
    })
  } catch {
    error.value = '控制失败，请检查连接'
  }
}

async function switchColor(color) {
  error.value = ''
  try {
    current.value.color = color
    await controlLight({
      mode: current.value.mode,
      color,
      brightness: current.value.brightness,
      effect: 'stable',
    })
  } catch {
    error.value = '控制失败，请检查连接'
  }
}

// Load initial state
getLightStatus()
  .then(data => {
    if (data) Object.assign(current.value, data)
  })
  .catch(() => {})
</script>

<style scoped>
.light-control h2 {
  font-size: 18px;
  margin-bottom: 16px;
}

.light-preview {
  width: 120px;
  height: 120px;
  margin: 0 auto 24px;
  border-radius: 50%;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  border: 3px solid #334155;
  transition: background 0.5s, opacity 0.5s;
}

.bulb {
  font-size: 36px;
}

.preview-label {
  font-size: 12px;
  color: #0f172a;
  margin-top: 4px;
}

.control-group {
  margin-bottom: 20px;
}

.control-group label {
  display: block;
  font-size: 13px;
  color: #94a3b8;
  margin-bottom: 8px;
}

.mode-grid {
  display: grid;
  grid-template-columns: 1fr 1fr 1fr;
  gap: 8px;
}

.mode-btn {
  padding: 10px 8px;
  background: #1e293b;
  border: 1px solid #334155;
  border-radius: 8px;
  color: #94a3b8;
  font-size: 13px;
  cursor: pointer;
  transition: all 0.2s;
}

.mode-btn.active {
  background: #1e3a5f;
  border-color: #3b82f6;
  color: #93c5fd;
}

.brightness-slider {
  width: 100%;
  appearance: none;
  height: 6px;
  border-radius: 3px;
  background: #334155;
  outline: none;
}

.brightness-slider::-webkit-slider-thumb {
  appearance: none;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  background: #3b82f6;
  cursor: pointer;
}

.color-row {
  display: flex;
  gap: 10px;
}

.color-btn {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  border: 2px solid transparent;
  cursor: pointer;
  transition: border-color 0.2s;
}

.color-btn.active {
  border-color: #e2e8f0;
}

.error {
  background: #7f1d1d;
  color: #fca5a5;
  padding: 10px 14px;
  border-radius: 8px;
  font-size: 13px;
}
</style>
