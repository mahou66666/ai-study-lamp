# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**心光伴学 (Heart Light Companion Learning)** — AI multimodal learning desk lamp for college student dormitory self-study scenarios. Built for the 2026 National College Student IoT Design Competition (Tuya Smart Track).

**Core principle:** One-click to start learning, system auto-manages lighting, timing, posture reminders, and AI suggestions. Feature-rich backend, minimal user interaction.

## Tech Stack

| Layer          | Technology                          |
| -------------- | ----------------------------------- |
| MCU            | ESP32 / Zhengdian Atom T5 AI Board  |
| Lighting       | WS2812B RGB LED ring (FastLED)      |
| Light sensor   | BH1750 (I2C)                        |
| Camera         | USB UVC 1080P → OpenCV / MediaPipe  |
| Backend        | Python FastAPI + SQLite             |
| Frontend       | Vue 3 / HTML5 + ECharts             |
| AI Agent       | LLM API (chat + tool calling)       |
| IoT Platform   | Tuya Developer Platform (TuyaOpen)  |
| Communication  | HTTP / WebSocket                    |

## Architecture

```
Perception Layer → Control Layer → Platform Service → AI Agent → Application Layer

BH1750 + Camera + Timer → ESP32/T5 + Vision Module → FastAPI Backend → LLM Agent → Web Frontend
                                                                       ↓
                                                                  WS2812B LED Ring
```

**Key data flow:** Sensors → Backend → Rule engine (high-frequency control) + AI Agent (language tasks) → Light commands → Hardware

**Rule vs AI split:** High-frequency actions (light supplement, energy saving, posture alerts) use rule logic. AI Agent handles only language understanding, suggestions, and report summaries.

## Directory Structure

```
ai-study-lamp/
├── hardware/                    # ESP32 PlatformIO project
│   ├── platformio.ini           # ESP32 + FastLED + BH1750 deps
│   └── src/main.cpp             # LED control, sensor reading, WiFi, offline buffer
├── backend/                     # Python FastAPI server
│   ├── main.py                  # App entry, CORS, lifespan
│   ├── requirements.txt         # fastapi, uvicorn, sqlalchemy, httpx
│   └── app/
│       ├── database.py          # SQLite setup with SQLAlchemy
│       ├── models/study.py      # 4 tables: study_session, sensor_record, light_control_log, ai_advice_log
│       ├── api/
│       │   ├── sensor.py        # POST /api/sensor/light, /vision, /sync
│       │   ├── light.py         # POST /api/light/control, GET /api/light/status
│       │   ├── study.py         # POST /api/study/start, /end, GET /api/study/status
│       │   ├── ai.py            # POST /api/ai/chat, GET /api/ai/preset (offline fallback)
│       │   └── report.py        # GET /api/report/today, /habits, /health
│       └── services/
│           ├── rule_engine.py   # Real-time sensor→action rules (light, alerts, away)
│           └── ai_agent.py      # LLM integration + rule-based fallback, tool definitions
├── frontend/                    # Vue 3 + Vite SPA
│   ├── vite.config.js           # Dev server + /api proxy to backend
│   └── src/
│       ├── App.vue              # Tab layout (status/ai/report/light), health polling
│       ├── api/index.js         # All backend API calls in one module
│       └── components/
│           ├── StatusPanel.vue  # Timer, state badge, start/relax/end buttons, 3s poll
│           ├── AiChat.vue       # Chat UI, quick replies, Web Speech API voice input, TTS output
│           ├── StudyReport.vue  # Today's stats, ECharts weekly trend & hourly distribution
│           └── LightControl.vue # Mode grid, brightness slider, color picker, live preview
├── ai-agent/                    # Vision detection + standalone AI Agent
│   ├── config.py                # Thresholds, camera settings, API URLs
│   ├── vision_detector.py       # MediaPipe face detection, calibration, head-down, focus score
│   ├── ai_agent.py              # LLM chat with tool calling, rule-based fallback
│   ├── prompts/system_prompt.txt # Detailed Chinese system prompt with examples
│   └── requirements.txt         # opencv-python, mediapipe, httpx
├── docs/                        # Documentation (API docs, wiring diagrams)
├── CLAUDE.md
└── 心光伴学：面向大学生宿舍自习场景的 AI 多模态学习台灯开发策划方案.md
```

## Development Commands

### Backend
```bash
cd backend
pip install -r requirements.txt
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### Frontend
```bash
cd frontend
npm install
npm run dev
```

### Hardware
```bash
# Using PlatformIO (recommended)
cd hardware
pio run
pio run --target upload
pio device monitor
```

### AI Agent (Vision)
```bash
cd ai-agent
pip install -r requirements.txt
python vision_detector.py
```

## Team Roles (4 people)

| Role     | Scope                                      |
| -------- | ------------------------------------------ |
| A        | Frontend — Web pages, visualization, UX    |
| B        | Backend + Database — FastAPI, APIs, DB     |
| C        | Hardware — ESP32, sensors, LEDs, Tuya DP   |
| D        | AI Agent — Vision detection, LLM, tool use |

## Key Design Decisions

- Camera vision runs on the laptop, NOT on ESP32 (simplifies dev)
- WS2812B uses independent 5V 2A/3A power supply with 330Ω resistor and 1000μF capacitor
- Version 1 focuses on local closed-loop first; Tuya platform integration comes after
- Low-head alerts: demo threshold 5–10s, real-use threshold 60–120s
- Study time reminders: 25/30/45/60 min options
- Ambient light supplement triggers at < 300 lux when user is present
