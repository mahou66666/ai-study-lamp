<template>
  <div class="app" :class="{ wide: isWideScreen }">
    <AppHeader />
    <TabBar :active-tab="currentTab" @change="currentTab = $event" />
    <main class="main-content">
      <StatusPanel v-if="currentTab === 'status'" />
      <AiChat v-else-if="currentTab === 'ai'" />
      <StudyReport v-else-if="currentTab === 'report'" />
      <LightControl v-else-if="currentTab === 'light'" />
    </main>
  </div>
</template>

<script setup>
import { ref, onMounted, onUnmounted, provide } from 'vue'
import AppHeader from './components/AppHeader.vue'
import TabBar from './components/TabBar.vue'
import StatusPanel from './components/StatusPanel.vue'
import AiChat from './components/AiChat.vue'
import StudyReport from './components/StudyReport.vue'
import LightControl from './components/LightControl.vue'
import { getSystemHealth } from './api/index.js'

const currentTab = ref('status')
const deviceOnline = ref(true)
const isWideScreen = ref(window.innerWidth >= 768)

let healthTimer = null
let failCount = 0

function handleResize() {
  isWideScreen.value = window.innerWidth >= 768
}

async function checkHealth() {
  try {
    const health = await getSystemHealth()
    if (health.status === 'ok' && health.database === 'connected') {
      failCount = 0
      deviceOnline.value = true
    } else {
      failCount++
      if (failCount >= 3) deviceOnline.value = false
    }
  } catch {
    failCount++
    if (failCount >= 3) deviceOnline.value = false
  }
}

provide('deviceOnline', deviceOnline)

onMounted(() => {
  checkHealth()
  healthTimer = setInterval(checkHealth, 5000)
  window.addEventListener('resize', handleResize)
})

onUnmounted(() => {
  clearInterval(healthTimer)
  window.removeEventListener('resize', handleResize)
})
</script>

<style>
@import './styles/tokens.css';

* {
  margin: 0;
  padding: 0;
  box-sizing: border-box;
}

html, body {
  background: var(--color-surface-1);
  color: var(--color-text-1);
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', 'PingFang SC',
    'Microsoft YaHei', 'Helvetica Neue', sans-serif;
  font-size: var(--text-base);
  line-height: 1.6;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
  min-height: 100vh;
  overflow-x: hidden;
}

button {
  font-family: inherit;
}

input {
  font-family: inherit;
}

.app {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
  padding-bottom: 56px;
  background:
    radial-gradient(ellipse at 50% 0%, hsl(215 90% 60% / 0.04) 0%, transparent 60%),
    var(--color-surface-1);
}

.app.wide {
  padding-left: 72px;
  padding-bottom: 0;
}

.main-content {
  flex: 1;
  padding: var(--space-4);
  max-width: 640px;
  margin: 0 auto;
  width: 100%;
}

@media (min-width: 768px) {
  .main-content {
    padding: var(--space-6) var(--space-4);
  }
}
</style>
