<template>
  <nav class="tab-bar" :class="{ 'side-bar': isWideScreen }">
    <button
      v-for="tab in tabs"
      :key="tab.key"
      class="tab-item"
      :class="{ active: activeTab === tab.key }"
      @click="$emit('change', tab.key)"
    >
      <component :is="tab.icon" :size="20" />
      <span class="tab-label">{{ tab.label }}</span>
    </button>
  </nav>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { IconPlay, IconMessage, IconChart, IconBulb } from '../icons/index.js'

defineProps({
  activeTab: { type: String, required: true },
})

defineEmits(['change'])

const tabs = [
  { key: 'status', label: '学习', icon: IconPlay },
  { key: 'ai', label: 'AI', icon: IconMessage },
  { key: 'report', label: '报告', icon: IconChart },
  { key: 'light', label: '灯光', icon: IconBulb },
]

const isWideScreen = ref(window.innerWidth >= 768)

function handleResize() {
  isWideScreen.value = window.innerWidth >= 768
}

onMounted(() => {
  window.addEventListener('resize', handleResize)
})

onUnmounted(() => {
  window.removeEventListener('resize', handleResize)
})
</script>

<style scoped>
.tab-bar {
  display: flex;
  background: var(--color-surface-1);
  border-top: 1px solid var(--color-surface-4);
  position: fixed;
  bottom: 0;
  left: 0;
  right: 0;
  z-index: 100;
}

.tab-bar.side-bar {
  position: fixed;
  top: 0;
  left: 0;
  bottom: 0;
  width: 72px;
  flex-direction: column;
  border-top: none;
  border-right: 1px solid var(--color-surface-4);
  padding-top: 72px;
}

.tab-item {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: var(--space-2) var(--space-1);
  min-height: 56px;
  background: none;
  border: none;
  border-top: 2px solid transparent;
  color: var(--color-text-3);
  font-size: var(--text-xs);
  cursor: pointer;
  transition: color 0.15s ease, border-color 0.15s ease, background 0.15s ease;
}

.tab-bar.side-bar .tab-item {
  border-top: none;
  border-left: 2px solid transparent;
  min-height: 64px;
}

.tab-item:hover {
  background: var(--color-surface-2);
  color: var(--color-text-2);
}

.tab-item:active {
  background: var(--color-surface-3);
  transform: scale(0.97);
}

.tab-item.active {
  color: var(--color-accent);
  border-top-color: var(--color-accent);
}

.tab-bar.side-bar .tab-item.active {
  border-left-color: var(--color-accent);
  border-top-color: transparent;
}

.tab-label {
  margin-top: var(--space-1);
  font-size: var(--text-xs);
}
</style>