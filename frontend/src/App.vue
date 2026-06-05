<template>
  <div class="app">
    <header class="app-header">
      <h1>心光伴学</h1>
      <span class="connection" :class="{ offline: !connected }">
        {{ connected ? '已连接' : '离线中' }}
      </span>
    </header>

    <nav class="tabs">
      <button
        v-for="tab in tabs"
        :key="tab.key"
        :class="{ active: currentTab === tab.key }"
        @click="currentTab = tab.key"
      >
        {{ tab.label }}
      </button>
    </nav>

    <main class="main-content">
      <StatusPanel v-if="currentTab === 'status'" />
      <AiChat v-else-if="currentTab === 'ai'" />
      <StudyReport v-else-if="currentTab === 'report'" />
      <LightControl v-else-if="currentTab === 'light'" />
    </main>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import StatusPanel from './components/StatusPanel.vue'
import AiChat from './components/AiChat.vue'
import StudyReport from './components/StudyReport.vue'
import LightControl from './components/LightControl.vue'

const tabs = [
  { key: 'status', label: '学习状态' },
  { key: 'ai', label: 'AI 助手' },
  { key: 'report', label: '学习报告' },
  { key: 'light', label: '灯光控制' },
]

const currentTab = ref('status')
const connected = ref(true)

let healthTimer = null

onMounted(() => {
  healthTimer = setInterval(async () => {
    try {
      const res = await fetch('/api/report/health')
      connected.value = res.ok
    } catch {
      connected.value = false
    }
  }, 5000)
})

onUnmounted(() => {
  clearInterval(healthTimer)
})
</script>

<style>
* {
  margin: 0;
  padding: 0;
  box-sizing: border-box;
}

body {
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
  background: #0f172a;
  color: #e2e8f0;
  min-height: 100vh;
}

.app {
  max-width: 480px;
  margin: 0 auto;
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}

.app-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 16px 20px;
  border-bottom: 1px solid #1e293b;
}

.app-header h1 {
  font-size: 20px;
  font-weight: 600;
}

.connection {
  font-size: 12px;
  padding: 4px 10px;
  border-radius: 12px;
  background: #065f46;
  color: #6ee7b7;
}

.connection.offline {
  background: #7f1d1d;
  color: #fca5a5;
}

.tabs {
  display: flex;
  border-bottom: 1px solid #1e293b;
}

.tabs button {
  flex: 1;
  padding: 12px 0;
  background: none;
  border: none;
  color: #64748b;
  font-size: 14px;
  cursor: pointer;
  border-bottom: 2px solid transparent;
  transition: all 0.2s;
}

.tabs button.active {
  color: #e2e8f0;
  border-bottom-color: #3b82f6;
}

.main-content {
  flex: 1;
  padding: 20px;
}
</style>
