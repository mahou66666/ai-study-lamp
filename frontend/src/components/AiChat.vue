<template>
  <div class="ai-chat">
    <!-- AI 离线降级提示条 -->
    <div v-if="aiOffline || !deviceOnline" class="offline-banner">
      {{ offlineBannerText }}
      <button class="banner-close" @click="aiOffline = false" aria-label="关闭">✕</button>
    </div>

    <!-- 消息列表 -->
    <div class="message-list" ref="msgContainer">
      <!-- 空状态 -->
      <template v-if="messages.length === 0 && !waiting">
        <div class="empty-state">
          <div class="empty-avatar">
            <IconMessage :size="24" color="var(--color-text-2)" />
          </div>
          <p class="empty-title">你好，我是学习助手</p>
          <p class="empty-hint">试试问我：</p>
          <ul class="empty-suggestions">
            <li>帮我分析当前学习状态</li>
            <li>什么样的灯光适合夜间学习</li>
            <li>我有点累，给我一些建议</li>
          </ul>
        </div>
      </template>

      <!-- 消息气泡 -->
      <div
        v-for="(msg, idx) in messages"
        :key="idx"
        class="message"
        :class="msg.role"
      >
        <div class="msg-bubble">
          <p>{{ msg.content }}</p>
          <div v-if="msg.meta" class="msg-meta">{{ msg.meta }}</div>
        </div>
        <div class="msg-footer">
          <span class="msg-time">{{ msg.time }}</span>
          <button
            v-if="msg.role === 'assistant' && msg.content"
            class="tts-btn"
            @click="speak(msg.content)"
            aria-label="朗读"
          >
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
              <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"></polygon>
              <path d="M19.07 4.93a10 10 0 0 1 0 14.14M15.54 8.46a5 5 0 0 1 0 7.07"></path>
            </svg>
          </button>
        </div>
      </div>

      <!-- 加载中占位 -->
      <div v-if="waiting" class="message assistant">
        <div class="msg-bubble typing-bubble">
          <span class="typing-dot"></span>
          <span class="typing-dot"></span>
          <span class="typing-dot"></span>
        </div>
      </div>
    </div>

    <!-- 快捷回复 -->
    <div class="quick-replies">
      <button
        v-for="(reply, idx) in quickReplies"
        :key="idx"
        class="quick-btn"
        @click="sendQuick(reply.text)"
        :class="{ flashed: reply.flashed }"
      >
        {{ reply.label }}
      </button>
    </div>

    <!-- 输入栏 -->
    <div class="input-bar">
      <button
        v-if="voiceSupported"
        class="voice-btn"
        :class="{ listening }"
        @click="toggleVoice"
        :aria-label="listening ? '停止语音' : '语音输入'"
      >
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" :stroke="listening ? '#fff' : 'var(--color-text-2)'" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3zM19 10v2a7 7 0 0 1-14 0v-2M12 19v4M8 23h8"></path>
        </svg>
      </button>
      <input
        v-model="inputText"
        @keyup.enter="send()"
        class="text-input"
        placeholder="说说你现在的状态..."
        :disabled="waiting"
      />
      <button
        class="send-btn"
        @click="send()"
        :disabled="!inputText.trim() || waiting"
        :aria-label="'发送'"
      >
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" :stroke="canSend ? '#fff' : 'var(--color-text-3)'" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <path d="M22 2L11 13M22 2l-7 20-4-9-9-4 20-7z"></path>
        </svg>
      </button>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, nextTick, onMounted, onUnmounted, inject } from 'vue'
import { chatWithAI, getPresetMessages } from '../api/index.js'
import { IconMessage } from '../icons/index.js'

const deviceOnline = inject('deviceOnline', ref(true))

const messages = ref([])
const inputText = ref('')
const waiting = ref(false)
const listening = ref(false)
const aiOffline = ref(false)
const msgContainer = ref(null)
const offlinePresets = ref([
  '抱歉，我暂时无法连接到服务器。先休息一下眼睛，看看远方吧。',
])

let failCount = 0
let recognition = null
const voiceSupported = ref(false)
let currentUtterance = null

const quickReplies = ref([
  { label: '我有点累', text: '我有点累，帮我调整一下', flashed: false },
  { label: '学不进去', text: '我有点烦，学不进去，怎么办', flashed: false },
  { label: '专注模式', text: '帮我进入专注模式', flashed: false },
  { label: '光线建议', text: '现在光线合适吗', flashed: false },
  { label: '休息一下', text: '我想休息一下', flashed: false },
  { label: '学习总结', text: '帮我总结一下今天的学习', flashed: false },
])

const canSend = computed(() => inputText.value.trim() && !waiting.value)
const offlineBannerText = computed(() =>
  deviceOnline.value
    ? 'AI 助手暂时离线，已启用预设建议'
    : '后端服务暂时离线，已启用预设建议'
)

const MODE_LABELS = {
  focus_white: '专注白光',
  night_warm: '夜间暖光',
  eye_care: '护眼补光',
  relax_breath: '放松呼吸',
  alert_blink: '提醒闪烁',
  eco_dim: '节能模式',
}

function getTime() {
  const d = new Date()
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

async function scrollToBottom() {
  await nextTick()
  if (msgContainer.value) {
    msgContainer.value.scrollTop = msgContainer.value.scrollHeight
  }
}

function speak(text) {
  if (!('speechSynthesis' in window) || !text) return
  // 中断当前朗读
  if (currentUtterance) {
    window.speechSynthesis.cancel()
  }
  try {
    const utterance = new SpeechSynthesisUtterance(text)
    utterance.lang = 'zh-CN'
    utterance.rate = 1.0
    currentUtterance = utterance
    utterance.onend = () => { currentUtterance = null }
    window.speechSynthesis.speak(utterance)
  } catch {
    // 静默失败
  }
}

async function send(text) {
  const content = text || inputText.value.trim()
  if (!content || waiting.value) return

  // 用户发送时中断 TTS
  if (currentUtterance) {
    window.speechSynthesis.cancel()
    currentUtterance = null
  }

  messages.value.push({
    role: 'user',
    content,
    time: getTime(),
  })
  inputText.value = ''
  waiting.value = true
  await scrollToBottom()

  try {
    const result = await chatWithAI(content)
    failCount = 0
    aiOffline.value = false

    const lightMode = result.lightMode || result.mode
    const brightness = result.brightness

    const replyText = result.reply || result.suggestion || '好的，我已经为你调整了'
    messages.value.push({
      role: 'assistant',
      content: replyText,
      meta: lightMode || brightness !== undefined
        ? `灯光已调至 ${MODE_LABELS[lightMode] || lightMode || '自定义'} · 亮度 ${brightness ?? '--'}`
        : null,
      time: getTime(),
    })

    // TTS 朗读
    speak(replyText)
  } catch {
    failCount++
    if (failCount >= 2) {
      aiOffline.value = true
    }
    const presets = offlinePresets.value
    messages.value.push({
      role: 'assistant',
      content: presets[Math.floor(Math.random() * presets.length)],
      time: getTime(),
    })
  }

  waiting.value = false
  await scrollToBottom()
}

function sendQuick(text) {
  const btn = quickReplies.value.find((r) => r.text === text)
  if (btn) {
    btn.flashed = true
    setTimeout(() => { btn.flashed = false }, 300)
  }
  send(text)
}

function initVoice() {
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition
  if (!SpeechRec) {
    voiceSupported.value = false
    return
  }
  voiceSupported.value = true

  recognition = new SpeechRec()
  recognition.lang = 'zh-CN'
  recognition.interimResults = false
  recognition.maxAlternatives = 1

  recognition.onresult = (event) => {
    const text = event.results[0][0].transcript
    listening.value = false
    send(text)
  }

  recognition.onerror = () => {
    listening.value = false
  }

  recognition.onend = () => {
    listening.value = false
  }
}

function toggleVoice() {
  if (!recognition) return
  if (listening.value) {
    recognition.stop()
    listening.value = false
  } else {
    try {
      recognition.start()
      listening.value = true
      // 5 秒自动停止
      setTimeout(() => {
        if (listening.value) {
          recognition.stop()
        }
      }, 5000)
    } catch {
      listening.value = false
    }
  }
}

onMounted(async () => {
  initVoice()
  try {
    const data = await getPresetMessages()
    if (Array.isArray(data.messages) && data.messages.length > 0) {
      offlinePresets.value = data.messages
    }
  } catch {
    // Keep the local fallback when the preset API is unavailable.
  }
})

onUnmounted(() => {
  if (recognition && listening.value) {
    recognition.stop()
  }
  if (currentUtterance) {
    window.speechSynthesis.cancel()
  }
})
</script>

<style scoped>
.ai-chat {
  display: flex;
  flex-direction: column;
  height: calc(100vh - 104px);
}

/* 离线提示条 */
.offline-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--space-2) var(--space-4);
  background: hsl(38 90% 55% / 0.15);
  color: var(--color-warning);
  font-size: var(--text-xs);
  border-radius: var(--radius-md);
  margin-bottom: var(--space-3);
  text-align: left;
}

.banner-close {
  background: none;
  border: none;
  color: var(--color-warning);
  cursor: pointer;
  font-size: var(--text-sm);
  padding: var(--space-1);
  min-width: 44px;
  min-height: 44px;
  display: flex;
  align-items: center;
  justify-content: center;
}

/* 消息列表 */
.message-list {
  flex: 1;
  overflow-y: auto;
  padding: var(--space-2) 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

/* 空状态 */
.empty-state {
  text-align: center;
  padding: var(--space-10) var(--space-4);
}

.empty-avatar {
  width: 64px;
  height: 64px;
  margin: 0 auto var(--space-4);
  border-radius: 50%;
  background: var(--color-surface-2);
  display: flex;
  align-items: center;
  justify-content: center;
}

.empty-title {
  font-size: var(--text-lg);
  color: var(--color-text-1);
  margin-bottom: var(--space-2);
}

.empty-hint {
  font-size: var(--text-sm);
  color: var(--color-text-2);
  margin-bottom: var(--space-2);
}

.empty-suggestions {
  list-style: none;
  font-size: var(--text-sm);
  color: var(--color-text-3);
  line-height: 2;
}

/* 消息气泡 */
.message {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  max-width: 85%;
}

.message.user {
  align-self: flex-end;
  align-items: flex-end;
}

.message.assistant {
  align-self: flex-start;
  align-items: flex-start;
}

.msg-bubble {
  padding: var(--space-3) var(--space-4);
  border-radius: var(--radius-md);
  font-size: var(--text-sm);
  line-height: 1.6;
  word-break: break-word;
}

.message.user .msg-bubble {
  background: var(--color-accent);
  color: #fff;
  border-bottom-right-radius: var(--radius-sm);
}

.message.assistant .msg-bubble {
  background: var(--color-surface-2);
  color: var(--color-text-1);
  border-bottom-left-radius: var(--radius-sm);
}

.msg-meta {
  margin-top: var(--space-1);
  padding-top: var(--space-1);
  border-top: 1px solid var(--color-surface-4);
  font-size: var(--text-xs);
  color: var(--color-text-2);
}

.msg-footer {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.msg-time {
  font-size: 10px;
  color: var(--color-text-3);
  padding: 0 var(--space-1);
}

/* TTS 按钮 */
.tts-btn {
  background: none;
  border: none;
  color: var(--color-text-3);
  cursor: pointer;
  padding: 2px;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: color 0.15s ease;
  min-width: 28px;
  min-height: 28px;
}

.tts-btn:hover {
  color: var(--color-text-1);
}

/* 打字动画 */
.typing-bubble {
  display: flex;
  gap: 6px;
  padding: var(--space-3) var(--space-4);
}

.typing-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--color-text-3);
  animation: typing-bounce 1.4s ease-in-out infinite;
}

.typing-dot:nth-child(2) {
  animation-delay: 0.2s;
}

.typing-dot:nth-child(3) {
  animation-delay: 0.4s;
}

@keyframes typing-bounce {
  0%, 60%, 100% { transform: translateY(0); opacity: 0.4; }
  30% { transform: translateY(-4px); opacity: 1; }
}

/* 快捷回复 */
.quick-replies {
  display: flex;
  gap: var(--space-2);
  padding: var(--space-2) 0;
  overflow-x: auto;
  scrollbar-width: none;
  flex-shrink: 0;
}

.quick-replies::-webkit-scrollbar {
  display: none;
}

.quick-btn {
  flex-shrink: 0;
  padding: var(--space-2) var(--space-3);
  background: var(--color-surface-2);
  border: 1px solid var(--color-surface-4);
  border-radius: var(--radius-full);
  color: var(--color-text-2);
  font-size: var(--text-xs);
  cursor: pointer;
  transition: all 0.15s ease;
  white-space: nowrap;
  min-height: 36px;
}

.quick-btn:hover {
  background: var(--color-surface-3);
  color: var(--color-text-1);
}

.quick-btn:active {
  transform: scale(0.97);
}

.quick-btn.flashed {
  background: var(--color-accent-muted);
  border-color: var(--color-accent);
  color: var(--color-accent);
}

/* 输入栏 */
.input-bar {
  display: flex;
  gap: var(--space-2);
  align-items: center;
  padding: var(--space-2) 0;
  flex-shrink: 0;
}

.voice-btn {
  width: 44px;
  height: 44px;
  border-radius: var(--radius-full);
  background: var(--color-surface-2);
  border: 1px solid var(--color-surface-4);
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  transition: all 0.15s ease;
}

.voice-btn:hover {
  background: var(--color-surface-3);
}

.voice-btn.listening {
  background: var(--color-danger);
  border-color: var(--color-danger);
  animation: pulse-ring 1.5s ease-in-out infinite;
}

.text-input {
  flex: 1;
  height: 44px;
  padding: 0 var(--space-4);
  background: var(--color-surface-2);
  border: 1px solid var(--color-surface-4);
  border-radius: var(--radius-full);
  color: var(--color-text-1);
  font-size: var(--text-sm);
  outline: none;
  transition: border-color 0.15s ease, box-shadow 0.15s ease;
}

.text-input::placeholder {
  color: var(--color-text-3);
}

.text-input:focus {
  border-color: var(--color-accent);
  box-shadow: 0 0 0 2px var(--color-accent-muted);
}

.text-input:disabled {
  opacity: 0.6;
}

.send-btn {
  width: 44px;
  height: 44px;
  border-radius: var(--radius-full);
  background: var(--color-accent);
  border: none;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  transition: all 0.15s ease;
}

.send-btn:hover:not(:disabled) {
  background: var(--color-accent-hover);
}

.send-btn:active:not(:disabled) {
  transform: scale(0.95);
}

.send-btn:disabled {
  background: var(--color-surface-3);
  cursor: not-allowed;
}
</style>
