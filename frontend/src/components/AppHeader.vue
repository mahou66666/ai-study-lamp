<template>
  <header class="app-header">
    <h1 class="app-title">心光伴学</h1>
    <div class="header-right">
      <span
        :class="['connection-status', connectionState]"
        :style="{ '--dot-color': dotColor }"
      >
        <span class="connection-dot" :class="{ pulse: connectionState === 'connecting' }"></span>
        <span class="connection-text">{{ connectionLabel }}</span>
      </span>
      <span class="current-time">{{ currentTime }}</span>
    </div>
  </header>
</template>

<script setup>
import { ref, computed, onMounted, onUnmounted, inject } from 'vue'

const deviceOnline = inject('deviceOnline', ref(true))

const currentTime = ref('')
const connectionState = computed(() => {
  if (deviceOnline.value === true) return 'connected'
  if (deviceOnline.value === 'connecting') return 'connecting'
  return 'offline'
})

const connectionLabel = computed(() => {
  if (connectionState.value === 'connected') return '服务已连接'
  if (connectionState.value === 'connecting') return '服务连接中'
  return '服务离线'
})

const dotColor = computed(() => {
  if (connectionState.value === 'connected') return 'var(--color-success)'
  if (connectionState.value === 'connecting') return 'var(--color-warning)'
  return 'var(--color-danger)'
})

function updateTime() {
  const d = new Date()
  const h = String(d.getHours()).padStart(2, '0')
  const m = String(d.getMinutes()).padStart(2, '0')
  currentTime.value = `${h}:${m}`
}

let timeTimer = null

onMounted(() => {
  updateTime()
  timeTimer = setInterval(updateTime, 30000)
})

onUnmounted(() => {
  clearInterval(timeTimer)
})
</script>

<style scoped>
.app-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: var(--space-4) var(--space-4);
  background: var(--color-surface-1);
  border-bottom: 1px solid var(--color-surface-4);
  position: sticky;
  top: 0;
  z-index: 100;
}

.app-title {
  font-size: var(--text-lg);
  font-weight: 600;
  color: var(--color-text-1);
  margin: 0;
}

.header-right {
  display: flex;
  align-items: center;
  gap: var(--space-4);
}

.connection-status {
  display: inline-flex;
  align-items: center;
  gap: var(--space-1);
  font-size: var(--text-xs);
}

.connection-status.connected {
  color: var(--color-success);
}

.connection-status.connecting {
  color: var(--color-warning);
}

.connection-status.offline {
  color: var(--color-danger);
}

.connection-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--dot-color);
  display: inline-block;
}

.connection-dot.pulse {
  animation: pulse-dot 1.5s ease-in-out infinite;
}

.connection-text {
  color: var(--color-text-2);
}


.current-time {
  font-size: var(--text-sm);
  color: var(--color-text-2);
  font-variant-numeric: tabular-nums;
}
</style>
