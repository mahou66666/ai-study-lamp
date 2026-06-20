# 心光伴学 - 后端部署说明

## 1. 环境要求

| 依赖 | 版本要求 | 说明 |
|------|----------|------|
| Python | >= 3.10 | 推荐 3.11+ |
| SQLite | >= 3.0 | 内置，无需额外安装 |
| FastAPI | 0.104+ | Web框架 |
| Uvicorn | 0.24+ | ASGI服务器 |
| SQLAlchemy | 2.0+ | ORM框架 |

## 2. 安装步骤

### 2.1 克隆项目

```bash
# 进入项目目录
cd d:\Projects\智能感知\ai-study-lamp-master\backend
```

### 2.2 创建虚拟环境（可选但推荐）

```bash
# Windows
python -m venv venv
venv\Scripts\activate

# Linux/macOS
python -m venv venv
source venv/bin/activate
```

### 2.3 安装依赖

```bash
pip install -r requirements.txt
```

## 3. 配置说明

### 3.1 环境变量配置

复制 `.env.example` 为 `.env` 并修改配置：

```bash
cp .env.example .env
```

编辑 `.env` 文件：

```env
# 数据库配置
DATABASE_URL=sqlite:///./study_lamp.db

# LLM 配置（可选）
LLM_API_KEY=your-api-key
LLM_API_BASE=https://api.openai.com/v1
LLM_MODEL=gpt-4o-mini

# 日志级别
LOG_LEVEL=INFO
```

### 3.2 配置项说明

| 配置项 | 默认值 | 说明 |
|--------|--------|------|
| DATABASE_URL | sqlite:///./study_lamp.db | 数据库连接地址 |
| LLM_API_KEY | 空 | OpenAI API密钥 |
| LLM_API_BASE | https://api.openai.com/v1 | LLM API基础地址 |
| LLM_MODEL | gpt-4o-mini | 使用的模型名称 |
| LOG_LEVEL | INFO | 日志级别 |

## 4. 数据库迁移

### 4.1 初始化迁移（首次部署）

```bash
# 创建迁移目录（如未创建）
alembic init alembic

# 生成初始迁移
alembic revision --autogenerate -m "initial schema"

# 执行迁移
alembic upgrade head
```

### 4.2 后续迁移

```bash
# 生成新迁移
alembic revision --autogenerate -m "your migration message"

# 执行迁移
alembic upgrade head
```

### 4.3 查看迁移状态

```bash
alembic current
alembic history
```

## 5. 启动方式

### 5.1 开发模式

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

### 5.2 生产模式

```bash
# 使用 Uvicorn 生产模式
uvicorn main:app --host 0.0.0.0 --port 8000 --workers 4

# 或使用 Gunicorn（需额外安装）
# pip install gunicorn
# gunicorn main:app -w 4 -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:8000
```

### 5.3 启动参数说明

| 参数 | 说明 |
|------|------|
| --reload | 开发模式，文件变更自动重启 |
| --host | 绑定地址，0.0.0.0 允许外部访问 |
| --port | 监听端口，默认 8000 |
| --workers | 工作进程数，建议为 CPU 核心数 |

## 6. 验证部署

### 6.1 健康检查

访问健康检查接口：

```bash
curl http://localhost:8000/
```

预期响应：

```json
{
  "service": "心光伴学 API",
  "version": "0.1.0",
  "status": "running",
  "database": "connected"
}
```

### 6.2 API 文档

启动服务后访问 Swagger UI：

```
http://localhost:8000/docs
```

### 6.3 运行单元测试

```bash
python -m pytest tests/ -v
```

预期结果：所有测试通过

## 7. API 接口列表

| 模块 | 接口 | 方法 | 说明 |
|------|------|------|------|
| 传感器 | `/api/sensor/light` | POST | 上报光照数据 |
| 传感器 | `/api/sensor/vision` | POST | 上报视觉数据 |
| 传感器 | `/api/sensor/sync` | POST | 批量同步离线数据 |
| 学习会话 | `/api/study/start` | POST | 开始学习会话 |
| 学习会话 | `/api/study/end` | POST | 结束学习会话 |
| 学习会话 | `/api/study/status` | GET | 获取当前状态 |
| 学习会话 | `/api/study/state` | POST | 更新学习状态 |
| 灯光 | `/api/light/control` | POST | 控制灯光 |
| 灯光 | `/api/light/status` | GET | 获取灯光状态 |
| 灯光 | `/api/light/logs` | GET | 获取控制日志 |
| AI | `/api/ai/chat` | POST | AI对话 |
| AI | `/api/ai/preset` | GET | 获取预设消息 |
| AI | `/api/ai/report-summary` | POST | 生成报告总结 |
| 报告 | `/api/report/today` | GET | 今日报告 |
| 报告 | `/api/report/habits` | GET | 7天习惯分析 |
| 报告 | `/api/report/session/{id}` | GET | 会话详情 |
| 系统 | `/` | GET | 健康检查 |

## 8. 目录结构说明

```
backend/
├── main.py                 # 应用入口
├── requirements.txt        # 依赖清单
├── alembic.ini            # Alembic配置
├── .env                   # 环境变量（不提交）
├── .env.example           # 环境变量示例
├── study_lamp.db          # SQLite数据库文件
├── app/                   # 应用代码
│   ├── api/               # API路由
│   ├── services/          # 服务层
│   ├── models/            # 数据库模型
│   ├── schemas/           # Pydantic模型
│   ├── middleware/        # 中间件
│   ├── utils/             # 工具函数
│   ├── config.py          # 配置管理
│   └── database.py        # 数据库连接
├── alembic/               # 数据库迁移
│   └── versions/          # 迁移版本
└── tests/                 # 测试用例
```

## 9. 常见问题

### 9.1 数据库连接失败

**问题**：启动时提示数据库连接失败

**解决方案**：
- 检查 `DATABASE_URL` 配置是否正确
- 确保数据库文件目录有读写权限
- SQLite 数据库文件会自动创建，确保父目录存在

### 9.2 端口被占用

**问题**：启动时提示端口已被占用

**解决方案**：
```bash
# 使用其他端口
uvicorn main:app --port 8080
```

### 9.3 依赖安装失败

**问题**：`pip install` 安装依赖失败

**解决方案**：
```bash
# 更新 pip
pip install --upgrade pip

# 单独安装失败的包
pip install fastapi uvicorn sqlalchemy
```

### 9.4 LLM 服务不可用

**问题**：AI 对话返回错误

**解决方案**：
- 检查 `LLM_API_KEY` 是否正确配置
- 确保网络可以访问 LLM API
- 服务会自动降级到 fallback 模式（关键字匹配）

## 10. 部署架构建议

### 开发环境

```
开发机器 → FastAPI (开发模式) → SQLite
```

### 生产环境

```
Nginx (反向代理) → Uvicorn (多进程) → SQLite
```

### 扩展建议

如需更高性能和并发支持，可考虑：
- 使用 PostgreSQL 替代 SQLite
- 添加 Redis 缓存
- 使用 Docker 容器化部署
- 配置 Nginx 反向代理和负载均衡

---

**文档版本**: v0.1.0  
**创建日期**: 2024年  
**适用项目**: 心光伴学 AI 台灯后端服务