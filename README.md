# TRAE SOLO — Demo

> ⚠️ **这是一个演示（Demo）项目**，用于展示 AI 聊天应用的基本架构和交互流程。  
> 完整的 Agent 实现请关注 **[LivingTreeAiAgent](https://github.com/your-org/LivingTreeAiAgent)**。

基于 FastAPI + opencode serve 的通用 AI 聊天应用，支持 RAG 文件检索、流式对话、语音输入、文件操作、会话共享。

## 快速启动

### 前置依赖

- **Python 3.10+**
- **Node.js 18+**（用于 opencode serve）
- **pip**（Python 包管理器）

### Windows

双击 `start.bat`，或在终端执行：

```batch
start.bat
```

### Linux / macOS

```bash
chmod +x start.sh
./start.sh
```

### 手动启动

```bash
# 1. 安装 opencode
npm install -g opencode

# 2. 安装 Python 依赖
pip install -r requirements.txt

# 3. 启动服务
python server.py
```

首次启动需等待 opencode serve 初始化（约 30 秒）。  
服务启动后访问 **http://127.0.0.1:8001**

## 功能

### 聊天

- Enter 发送消息，Shift+Enter 换行
- 流式输出（AI 逐段生成回复）
- 多轮对话历史自动保存到 SQLite 和浏览器 localStorage
- AI 回复支持 **一键复制** 和 **重新生成**
- 通用 AI 助手，不限定代码或 HTMX 领域

### 语音输入

点击输入框旁的麦克风按钮，录制语音后自动转写为文字。  
后端使用 `faster-whisper`（本地模型，无需联网）。

### 文件系统

- **挂载文件夹**: 点击顶部「选择文件夹」，将本地项目挂载到 RAG 索引
- **自动索引**: 挂载后自动索引支持的文本文件（50+ 扩展名）
- **文件监听**: `watchdog` 实时监控文件变化，增量更新索引
- **文件操作**: 通过 `/fs/read` `/fs/write` `/fs/list` 管理文件
- **差异对比**: AI 生成的文件修改建议可预览差异并确认应用

### RAG 检索增强

- 基于 TF-IDF + 字符二元组的向量检索
- 挂载文件夹自动索引，构建 SQLite 向量库
- 每次对话自动检索相关代码上下文注入 prompt
- 文件变化自动增量重索引（3 秒防抖）

### 模型切换

- 右侧面板下拉框选择模型（默认 3 个可用模型）
- 每 5 分钟自动刷新可用模型列表
- 支持通过 opencode serve 提供的多个免费模型

### 会话管理

- 左侧边栏列出所有会话
- 双击会话名称可重命名
- 新建、删除、切换会话
- 对话上下文统计（字符数 / token 数）
- Token 消耗统计（输入/输出）

### 分享

- AI 回复的「分享」按钮生成二维码
- 手机扫码进入独立移动端页面，支持继续对话

### 代码块

- 语法高亮（highlight.js github-dark 主题）
- HTML/SVG/XML 代码块可点击预览（沙箱 iframe）
- AI 的文件写操作（`文件写操作:` 标记）可预览 diff 并应用

## 技术架构

### 存储

| 存储 | 技术 | 说明 |
|------|------|------|
| 会话数据 | **SQLite** (`trae_solo.db`) | sessions + settings 表 |
| RAG 向量库 | **SQLite** (`rag_index.db`) | TF-IDF 稀疏向量索引 |
| 前端状态 | **localStorage** | 会话 ID、模型选择、UI 状态 |

### AI Provider 体系

- **BaseProvider** — Protocol 接口定义（`stream`, `chat`, `list_models`, `cleanup`）
- **OpenCodeProvider** — 默认，对接 opencode serve API
- **OpenAIProvider** — 兼容 OpenAI API
- **OllamaProvider** — 本地 Ollama 模型

## 项目结构

```
├── app/                        # 后端应用包
│   ├── __init__.py
│   ├── config.py               # 配置常量
│   ├── database.py             # SQLite 持久化层
│   ├── file_watcher.py         # watchdog 文件监听
│   ├── main.py                 # FastAPI 应用创建 + lifespan
│   ├── state.py                # 全局共享状态
│   ├── tokenizer.py            # tiktoken 分词计数
│   ├── providers/              # AI Provider 插件体系
│   │   ├── base.py             # BaseProvider 协议
│   │   ├── opencode.py         # opencode serve provider
│   │   ├── openai.py           # OpenAI 兼容 API
│   │   └── ollama.py           # Ollama 本地模型
│   └── routers/                # API 路由
│       ├── chat.py             # /chat/stream 流式对话
│       ├── fs.py               # /fs/* 文件操作
│       ├── info.py             # /models, /context/stats
│       ├── sessions.py         # /sessions 会话管理
│       └── voice.py            # /voice/transcribe 语音转录
├── static/                     # 前端静态资源
│   ├── index.html              # 主页面
│   ├── manifest.json           # PWA 清单
│   ├── sw.js                   # Service Worker
│   ├── css/chat.css            # 样式（TRAE SOLO 设计系统）
│   └── js/
│       ├── app.js              # 主应用逻辑
│       └── stream-manager.js   # 流式连接管理
├── server.py                   # 入口文件
├── rag.py                      # RAG 引擎
├── Dockerfile                  # Docker 构建
├── docker-compose.yml          # Docker 编排
├── requirements.txt            # Python 依赖
├── start.bat                   # Windows 一键启动
└── start.sh                    # Linux/macOS 一键启动
```

## API 端点

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/` | 主页面 |
| GET | `/models` | 可用模型列表 |
| GET | `/context/stats` | 对话上下文 + RAG + 会话统计 |
| GET | `/api/session/{id}` | 获取会话数据 |
| GET | `/share/{id}` | 共享会话页面（移动端） |
| POST | `/chat/stream` | 流式对话 |
| POST | `/chat/send` | 发送消息（兼容） |
| POST | `/fs/mount` | 挂载文件夹 |
| POST | `/fs/unmount` | 卸载文件夹 |
| POST | `/fs/reindex` | 重新索引 |
| GET | `/fs/status` | 挂载状态 |
| POST | `/fs/read` | 读取文件 |
| POST | `/fs/write` | 写入文件 |
| POST | `/fs/list` | 列出目录 |
| GET | `/sessions` | 会话列表 |
| POST | `/sessions/{id}/delete` | 删除会话 |
| POST | `/voice/transcribe` | 语音转文字 |

## Docker

```bash
docker compose up --build
```

服务运行在 **http://localhost:8001**

## 配置

编辑 `app/config.py` 可调整以下参数：

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `DB_PATH` | `trae_solo.db` | 主 SQLite 数据库路径 |
| `RAG_DB_PATH` | `rag_index.db` | SQLite 向量库路径 |
| `FILE_READ_LIMIT` | 256KB | 文件读取大小限制 |
| `FILE_PREVIEW_LINES` | 200 | 预览行数 |

## 环境要求

- **系统**: Windows 10+, Linux, macOS
- **内存**: 最低 2GB（推荐 4GB+，含 opencode serve）
- **磁盘**: 500MB+（含 Python 依赖和 faster-whisper 模型）
- **网络**: 首次启动需联网安装依赖

## Provider 配置

### opencode（默认）

通过 `npm install -g opencode` 安装，自动管理。  
默认模型：`minimax-m2.5-free`、`nemotron-3-super-free`、`big-pickle`

### OpenAI

需设置 API Key，在 `app/main.py` 中修改 Provider 初始化：

```python
state.provider = OpenAIProvider(ProviderConfig(
    base_url="https://api.openai.com/v1",
    api_key="sk-xxx",
    model="gpt-4o-mini",
))
```

### Ollama

本地运行 Ollama 后：

```python
state.provider = OllamaProvider(ProviderConfig(
    base_url="http://127.0.0.1:11434",
    model="llama3.2",
))
```

## 完整 Agent

> 🚀 如需完整的 Agent 功能（自主决策、工具调用、多步骤任务、代码生成等），请移步：
> 
> **[LivingTreeAiAgent](https://github.com/your-org/LivingTreeAiAgent)**

---

## License

MIT
