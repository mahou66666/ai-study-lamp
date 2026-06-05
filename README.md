# 心光伴学

面向大学生宿舍自习场景的 AI 多模态学习台灯。按一下"开始学习"，系统自动管理灯光、计时、坐姿提醒和 AI 学习建议。

2026 年全国大学生物联网设计竞赛 · 涂鸦智能赛道。

---

## 项目简介

传统台灯只管照明，智能台灯需要用户手动操作 App。心光伴学做的事是：**用户一键开始学习，其余交给系统**。

| 能力 | 实现方式 |
|------|----------|
| 环境光自适应补光 | BH1750 传感器 + 规则引擎，低于 300 lux 自动补光 |
| 低头过久提醒 | USB 摄像头 + MediaPipe 人脸检测，本地处理不传图像 |
| 学习过久休息提醒 | 番茄钟式计时，45 分钟提醒一次 |
| 离座节能 | 检测到人离开后自动调暗灯光 |
| 夜间低打扰 | 23:00 后自动切换暖光，降低亮度 |
| AI 学习建议 | LLM 对话 + 规则 fallback，灯光模式推荐、情绪疏导 |

---

## 系统架构

```
感知层              控制层              平台服务层          AI Agent 层       应用层

BH1750 ──┐        ┌──────────┐       ┌──────────┐       ┌──────────┐     ┌──────────┐
          ├────────┤  ESP32   │──HTTP─→│          │       │          │     │  Vue 3   │
WS2812B ──┘        │  (C)     │←──HTTP─│ FastAPI  │←──→│  LLM API │     │  前端    │
                    └──────────┘       │  (B)     │       │  (D)     │     │  (A)     │
摄像头 ────────────→ 笔记本            │          │       │          │     │          │
                    MediaPipe          └──────────┘       └──────────┘     └──────────┘
                    (D)
```

- **ESP32** 负责传感器采集和 LED 控制，每 2s 拉取一次灯光指令
- **笔记本** 运行视觉检测（MediaPipe 人脸检测）和 AI 对话
- **后端** 是数据中枢：接收传感器数据、执行规则引擎、转发 AI 请求
- **前端** 是用户界面：状态、AI 对话、学习报告、灯光控制

---

## 技术栈

| 层 | 技术 |
|----|------|
| 硬件 | ESP32 / Arduino / FastLED / BH1750 |
| 后端 | Python FastAPI / SQLAlchemy / SQLite |
| 前端 | Vue 3 + Vite / ECharts / Web Speech API |
| 视觉 | OpenCV / MediaPipe Face Detection |
| AI | OpenAI 兼容 API / function calling / 规则 fallback |
| IoT | 涂鸦开发者平台（版本 2） |

---

## 目录结构

```
ai-study-lamp/
├── hardware/              # ESP32 固件（PlatformIO）
│   ├── platformio.ini
│   └── src/main.cpp
├── backend/               # FastAPI 后端
│   ├── main.py
│   └── app/
│       ├── api/           # 5 个路由模块
│       ├── models/        # ORM 模型（4 张表）
│       └── services/      # 规则引擎 + AI Agent
├── frontend/              # Vue 3 前端
│   └── src/
│       ├── App.vue        # 4 标签页布局
│       ├── api/index.js   # API 调用封装
│       └── components/    # 4 个页面组件
├── ai-agent/              # 视觉检测 + AI 对话
│   ├── vision_detector.py
│   ├── ai_agent.py
│   └── prompts/
├── docs/                  # 开发方案文档
│   ├── 前端UI设计方案.md
│   ├── 后端开发方案.md
│   ├── 硬件开发方案.md
│   └── 算法设计方案.md
└── CLAUDE.md              # 项目开发指引
```

---

## 快速开始

### 后端

```bash
cd backend
python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env       # 编辑 .env 填入 LLM_API_KEY
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

API 文档：启动后访问 `http://127.0.0.1:8000/docs`

### 前端

```bash
cd frontend
npm install
npm run dev                # 默认 http://127.0.0.1:5173
```

开发模式下 `/api` 请求自动代理到后端 `127.0.0.1:8000`。

### 硬件

```bash
cd hardware
# 1. 复制 src/secrets.example.cpp → src/secrets.cpp，填入 WiFi 凭据
# 2. 按 docs/硬件开发方案.md 第 2 节完成接线
pio run
pio run --target upload
pio device monitor
```

### 视觉检测

```bash
cd ai-agent
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
python vision_detector.py          # 默认使用摄像头 0
python vision_detector.py --debug  # 显示检测预览窗口
```

---

## 团队分工

| 成员 | 方向 | 目录 | 接口人 |
|------|------|------|--------|
| A | 前端 | `frontend/` | B |
| B | 后端 + 数据库 | `backend/` | 全部 |
| C | 硬件 | `hardware/` | B |
| D | AI Agent | `ai-agent/` | B |

**沟通规则**：每人只与 B 对接，不跨模块直接通信。API 变更须先在团队群内同步再提交代码。

---

## 文档索引

| 文档 | 内容 |
|------|------|
| [CLAUDE.md](CLAUDE.md) | 项目开发指引、技术栈、命令速查 |
| [docs/前端UI设计方案.md](docs/前端UI设计方案.md) | 设计系统、组件规格、响应式布局、交互规范 |
| [docs/后端开发方案.md](docs/后端开发方案.md) | API 响应格式、数据库设计、服务层、接口设计 |
| [docs/硬件开发方案.md](docs/硬件开发方案.md) | BOM、引脚接线、固件架构、离线缓冲、按键设计 |
| [docs/算法设计方案.md](docs/算法设计方案.md) | 视觉检测算法、AI Agent、隐私保护、参数速查 |
| [docs/项目规范与注意事项.md](docs/项目规范与注意事项.md) | Git 工作流、代码规范、数据契约、安全红线 |
| [策划方案](心光伴学：面向大学生宿舍自习场景的%20AI%20多模态学习台灯开发策划方案.md) | 项目完整规划（20 章） |

---

## 分支规范

```
main          ← 稳定版本
  └── develop ← 开发主线
        ├── feature/frontend-xxx
        ├── feature/backend-xxx
        ├── feature/hardware-xxx
        └── feature/ai-xxx
```

提交信息格式：`feat: 描述` / `fix: 描述` / `refactor: 描述` / `docs: 描述` / `chore: 描述`

---

## 安全提醒

- WiFi 密码、LLM API Key、云服务密钥 **绝不提交到仓库**
- 视觉检测 **不上传任何图像**——所有摄像头画面只在笔记本内存中处理
- 提交前运行 `git status` 确认没有敏感文件
- 详细安全规范见 [docs/项目规范与注意事项.md](docs/项目规范与注意事项.md) 第七节

---

## License

本项目为 2026 年全国大学生物联网设计竞赛参赛作品。
