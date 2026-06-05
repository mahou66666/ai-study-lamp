<template>
  <div class="ai-chat">
    <div class="messages" ref="msgContainer">
      <div
        v-for="(msg, i) in messages"
        :key="i"
        class="message"
        :class="msg.role"
      >
        <div class="msg-content">{{ msg.content }}</div>
        <div v-if="msg.meta" class="msg-meta">
          {{ msg.meta }}
        </div>
      </div>
      <div v-if="waiting" class="message assistant">
        <div class="typing">思考中...</div>
      </div>
    </div>

    <div class="input-area">
      <div class="quick-actions">
        <button
          v-for="q in quickReplies"
          :key="q"
          class="quick-btn"
          @click="send(q)"
        >
          {{ q }}
        </button>
      </div>
      <div class="input-row">
        <button class="mic-btn" @click="toggleVoice" :class="{ listening: listening }">
          {{ listening ? '⏹' : '🎤' }}
        </button>
        <input
          v-model="input"
          @keyup.enter="send()"
          placeholder="输入你的状态..."
          class="text-input"
          :disabled="!online"
        />
        <button @click="send()" class="send-btn" :disabled="!input.trim() || waiting">
          发送
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, nextTick, onMounted } from 'vue'
import { chatWithAI, getPresetMessages } from '../api/index.js'

const messages = ref([
  { role: 'assistant', content: '你好！我是心光，你的学习陪伴助手。告诉我你现在的状态，我会帮你调整灯光和给出建议。' },
])
const input = ref('')
const waiting = ref(false)
const online = ref(true)
const listening = ref(false)
const msgContainer = ref(null)

const quickReplies = [
  '我有点累',
  '我有点烦，学不进去',
  '帮我进入专注模式',
  '我想休息一下',
]

let recognition = null

function initVoice() {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition
  if (!SpeechRecognition) return

  recognition = new SpeechRecognition()
  recognition.lang = 'zh-CN'
  recognition.interimResults = false

  recognition.onresult = (event) => {
    const text = event.results[0][0].transcript
    input.value = text
    listening.value = false
    send()
  }

  recognition.onerror = () => {
    listening.value = false
  }

  recognition.onend = () => {
    listening.value = false
  }
}

function toggleVoice() {
  if (!recognition) {
    initVoice()
    if (!recognition) {
      alert('您的浏览器不支持语音识别，请使用 Chrome 或 Edge')
      return
    }
  }

  if (listening.value) {
    recognition.stop()
    listening.value = false
  } else {
    recognition.start()
    listening.value = true
  }
}

async function send(text) {
  const msg = text || input.value.trim()
  if (!msg || waiting.value) return

  messages.value.push({ role: 'user', content: msg })
  input.value = ''
  waiting.value = true

  await nextTick()
  if (msgContainer.value) {
    msgContainer.value.scrollTop = msgContainer.value.scrollHeight
  }

  try {
    const result = await chatWithAI(msg)
    messages.value.push({
      role: 'assistant',
      content: result.suggestion,
      meta: `模式: ${result.lightMode} | 亮度: ${result.brightness}`,
    })

    // Speak the suggestion
    if ('speechSynthesis' in window) {
      const utterance = new SpeechSynthesisUtterance(result.suggestion)
      utterance.lang = 'zh-CN'
      utterance.rate = 1.0
      window.speechSynthesis.speak(utterance)
    }
  } catch {
    messages.value.push({
      role: 'assistant',
      content: '抱歉，AI 助手暂时不可用，请稍后重试。',
    })
    online.value = false
  }

  waiting.value = false
  await nextTick()
  if (msgContainer.value) {
    msgContainer.value.scrollTop = msgContainer.value.scrollHeight
  }
}

onMounted(() => {
  initVoice()
})
</script>

<style scoped>
.ai-chat {
  display: flex;
  flex-direction: column;
  height: calc(100vh - 120px);
}

.messages {
  flex: 1;
  overflow-y: auto;
  padding: 8px 0;
}

.message {
  margin-bottom: 16px;
  max-width: 85%;
}

.message.user {
  margin-left: auto;
}

.message.user .msg-content {
  background: #3b82f6;
  color: white;
  border-radius: 16px 16px 4px 16px;
  padding: 12px 16px;
}

.message.assistant .msg-content {
  background: #1e293b;
  border-radius: 16px 16px 16px 4px;
  padding: 12px 16px;
  line-height: 1.6;
}

.msg-meta {
  font-size: 11px;
  color: #64748b;
  margin-top: 4px;
  padding-left: 16px;
}

.typing {
  color: #64748b;
  font-style: italic;
  padding: 12px 16px;
}

.quick-actions {
  display: flex;
  gap: 8px;
  margin-bottom: 12px;
  flex-wrap: wrap;
}

.quick-btn {
  padding: 6px 14px;
  background: #1e293b;
  border: 1px solid #334155;
  border-radius: 16px;
  color: #94a3b8;
  font-size: 13px;
  cursor: pointer;
  white-space: nowrap;
}

.quick-btn:hover {
  background: #334155;
  color: #e2e8f0;
}

.input-row {
  display: flex;
  gap: 8px;
}

.mic-btn {
  width: 44px;
  height: 44px;
  border-radius: 22px;
  border: 1px solid #334155;
  background: #1e293b;
  font-size: 18px;
  cursor: pointer;
  flex-shrink: 0;
}

.mic-btn.listening {
  background: #7f1d1d;
  border-color: #dc2626;
}

.text-input {
  flex: 1;
  padding: 10px 14px;
  background: #1e293b;
  border: 1px solid #334155;
  border-radius: 22px;
  color: #e2e8f0;
  font-size: 14px;
  outline: none;
}

.text-input:focus {
  border-color: #3b82f6;
}

.send-btn {
  padding: 10px 18px;
  background: #3b82f6;
  border: none;
  border-radius: 22px;
  color: white;
  font-size: 14px;
  cursor: pointer;
  flex-shrink: 0;
}

.send-btn:disabled {
  background: #334155;
  color: #64748b;
  cursor: not-allowed;
}
</style>
