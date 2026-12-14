# 智课 PPT · AI 教学课件生成平台

让教师输入一句课程描述，AI 自动分析需求、规划大纲、生成教学内容，并输出可直接下载使用、可编辑的 **真实 PPTX** 课件。支持历史课程管理、AI 老师语音讲解（文字同步高亮）、暗黑模式、网页端入场动画 / 自动播放 / 全屏演示。

功能亮点：

- **真实 AI 生成**：需求分析 → 大纲 → 内容 → 质检 → PPTX 排版，14 种内页版式；未配置密钥时明确提示，不伪造结果。
- **AI 老师讲解**：逐页讲稿 + 服务端 TTS 语音，课件上同步高亮正在讲解的内容；语速 / 静音 / 暂停 / 重讲可控。
- **网页演示体验**：幻灯片自然入场与逐条 stagger 动画、自动播放进度条、全屏演示（原生全屏失败自动降级整屏视图）。
- **暗黑模式**：跟随系统 + 本地记忆 + 无闪烁切换；课件幻灯片本身保持浅色以保证投影效果。
- **全员游客 · 数据共享**：无账户体系，所有人以游客进入，课程数据全局共享同步（不隔离）。
- **真实 PPTX 下载**：python-pptx / 云端 writer 生成可编辑 PowerPoint 文件（导出不含网页动画）。

## 项目结构

```
tz/
├── frontend/   Next.js 15 + React 19 + TypeScript + Tailwind CSS（首页 + 课件预览 + AI 老师讲解）
├── backend/    FastAPI + python-pptx + SQLite（AI 编排 + PPTX 生成 + 讲稿/TTS + 持久化）
└── README.md
```

数据持久化：`backend/data/zhike.db`（SQLite，课程元数据 + 讲稿缓存），PPTX 与音频缓存位于 `backend/data/`。
访问模型：无账户体系，所有访客以游客身份进入；课程列表返回全部课程，全局共享同步（不按浏览器隔离）。历史遗留课件同样对所有人可见。

## 一、配置 AI API（必需）

AI 密钥只保存在后端环境变量中，不会暴露给前端。支持任何 **OpenAI 兼容接口**。

```bash
cd backend
copy .env.example .env      # Windows（Linux/macOS 用 cp）
```

编辑 `backend/.env`：

| 变量 | 说明 | 示例 |
|---|---|---|
| `LLM_API_KEY` | API 密钥（必填） | `sk-...` |
| `LLM_BASE_URL` | 兼容接口地址 | `https://api.deepseek.com/v1` |
| `LLM_MODEL` | 模型名称 | `deepseek-chat` |
| `TTS_MODEL` | 语音合成模型（可选，默认 `qwen3-tts-flash`） | `qwen3-tts-flash` |
| `TTS_VOICE` | 音色（可选，默认 `Cherry`） | `Cherry` / `Serena` / `Ethan` |

TTS 复用同一服务商的 DashScope 原生语音接口（`/api/v1/services/aigc/multimodal-generation/generation`），无需额外密钥。
若服务端语音不可用，前端自动回退浏览器 Web Speech API 本地中文语音（逐段播放事件同步）。

常用服务商配置：

- **DeepSeek**：`LLM_BASE_URL=https://api.deepseek.com/v1`，`LLM_MODEL=deepseek-chat`
- **OpenAI**：`LLM_BASE_URL=https://api.openai.com/v1`，`LLM_MODEL=gpt-4o-mini`
- **通义千问**：`LLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1`，`LLM_MODEL=qwen-plus`
- **Moonshot**：`LLM_BASE_URL=https://api.moonshot.cn/v1`，`LLM_MODEL=moonshot-v1-8k`

> 未配置密钥时，网站会明确提示「AI 尚未配置」，不会伪造生成结果。

## 二、启动后端（FastAPI，端口 8000）

需要 Python 3.10+：

```bash
cd backend
python -m venv .venv
.venv\Scripts\activate        # Windows（Linux/macOS 用 source .venv/bin/activate）
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

健康检查：浏览器打开 `http://localhost:8000/api/health`，`ai_configured` 为 `true` 即配置成功。

## 三、启动前端（Next.js，端口 3000）

需要 Node.js 18+：

```bash
cd frontend
npm install
npm run dev
```

打开 **http://localhost:3000** 即可使用。

如后端不在本机 8000 端口，可在 `frontend/.env.local` 中设置：

```
NEXT_PUBLIC_API_URL=http://你的后端地址:8000
```

## 使用流程

1. 首页输入课程描述（如「制作一节 Python print() 打印语句入门课程，适合零基础学生」）。
2. 点击「✨ 生成 PPT」，等待 AI 分析需求 → 生成大纲 → 生成内容 → 排版 PPTX（约 30~90 秒）。
3. 课件自动保存到「历史课程」（全员共享），刷新/重开浏览器后仍可查看、重命名、删除。
4. 自动进入预览页：左侧缩略图切换、中间大预览（支持 ←/→ 键翻页）、右侧课程信息；底部播放栏支持自动播放（6 秒/页 + 进度条）与全屏演示；右上角可切换暗黑模式。
5. 点击「🎓 AI 老师讲解」：AI 逐页生成讲稿并语音讲课，PPT 上正在讲解的内容出现同步高亮框；
   面板支持开始/暂停/继续/上一页/下一页/重新讲解本页/结束、语速 0.7~1.5x、语音开关（静音时高亮仍按语音时长推进）。
6. 点击「⬇ 下载 PPT」获取真实 `.pptx` 文件，可用 PowerPoint / WPS 打开并继续编辑。
7. 不满意可点击「↻ 重新生成」。

## API 一览

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/api/health` | 健康检查与 AI 配置状态 |
| POST | `/api/generate` | `{prompt}` → 生成课件并入库，返回幻灯片 JSON |
| GET | `/api/decks` | 全部历史课程列表（全员共享） |
| GET | `/api/decks/{id}` | 获取课件数据（预览用） |
| PATCH | `/api/decks/{id}` | `{title}` 重命名（同步重建 PPTX 封面） |
| DELETE | `/api/decks/{id}` | 删除课程记录及关联文件 |
| GET | `/api/decks/{id}/download` | 下载 PPTX 文件 |
| POST | `/api/decks/{id}/lecture` | `{slide_index}` → 该页讲稿（分段 + 元素 ref，缓存） |
| POST | `/api/tts` | `{text}` → 合成语音 WAV（按文本缓存） |

生成的课件保存在 `backend/data/{id}/`（`deck.json` + `course.pptx`），元数据在 `zhike.db`。

## 云端部署（Qoder Sites）

`frontend/functions/` 为云端 Edge Function 实现（与本地 FastAPI 同口径）：`index.ts` 入口、`routes.ts` 业务路由、`llm.ts`/`tts.ts` AI 与语音、`pptx.ts` 云端 PPTX writer、`content.ts` 内容编排；数据存云数据库（`decks`/`lectures` 表），PPTX 存云 Storage。

- 构建静态导出：`MSYS2_ENV_CONV_EXCL='*' BUILD_TARGET=export NEXT_PUBLIC_API_URL=/functions/v1/app npx next build`（产物 `frontend/out/`）。
- 密钥仅通过站点 Secrets 注入（`LLM_API_KEY`），绝不进入前端代码或聊天。
- 在线访问：**https://zhike-ppt-gtsvu5458fb.qoder.zone**

## 测试

```bash
cd backend
python tests/test_builder.py   # 验证 PPTX 排版管线（不需要 API 密钥）
```