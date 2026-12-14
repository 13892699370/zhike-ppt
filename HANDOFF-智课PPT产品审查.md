# 智课 PPT · 产品审查与优化 交接文档

生成时间：2026-12-10
上一会话中断原因：模型每日额度耗尽（403 Daily allowance exhausted），四路审查子代理全部失败。

---

## 0. 一句话状态

任务停在**第一阶段刚起步**：环境已核查、前后端曾成功启动并通过健康检查，但**没有产出任何审查结论，没有修改任何一行源码，没有做 UI 实测，没有出报告**。用户数据完好。

---

## 1. 任务目标（用户原始要求）

对已完成的「智课 PPT」做专业、严格、全面的产品审查，**主动挑毛病并直接动手优化代码**，不是只交报告。八个阶段：

1. **全面检查**：读完整代码，理解架构 / 前端页面 / 后端接口 / 数据库 / AI 调用 / PPT 生成 / 历史课程 / AI 老师讲解 / 语音合成 / 文字同步高亮；**必须实际启动项目体验真实页面与交互**；UI 检查要求使用「BoardUI Skill」。
2. **UI/UX 挑刺**：首页（简洁度、第一眼可理解性、输入框突出度、历史课程布局、无意义空白、视觉层级、按钮统一、廉价 AI 模板感）；PPT 页（预览区大小、缩略图、讲解面板是否挤压阅读、16:9 比例、错位、切换流畅度、按钮数量）；AI 老师讲解（直观性、高亮准确性与自然度、语音文字同步、暂停继续、卡顿、重复讲解、不自然等待）；历史课程（易找、重命名便利、删除确认、空状态、数据恢复）。
3. **软件质量**：加载慢、重复请求、内存泄漏、React 重复渲染、DB 查询效率、接口异常未处理、连点重复生成、PPTX 生成失败、刷新丢数据、密钥暴露、数据隔离、移动端、浏览器兼容、代码结构、死代码与无用依赖；以及 AI 内容质量（知识错误、重复、教学逻辑混乱、文字溢出、代码示例错误、讲稿与 PPT 不匹配）。
4. **每个问题给出**：问题描述 / 出现原因 / 用户影响 / 推荐方案 / 优先级（P0 严重必修、P1 重要、P2 体验、P3 细节）。
5. **直接改代码**：UI、设计规范统一、布局、交互动画、Bug、代码结构、加载速度、AI 请求逻辑、错误处理、移动端。要求成熟商业 SaaS 质感，**不过度设计**。
6. **绝对不可破坏的功能**（见第 7 节）；改前先理解现有实现；不用假数据替代真实数据；不删已实现功能；DB 结构变更必须给安全迁移方案；API 改动必须前后端兼容。
7. **最终测试 17 步**：打开网站 → 输入 Python print() 教学主题 → 生成 PPT → 检查内容 → 下载 PPT → 返回首页 → 查看历史 → 重开旧课程 → 重命名 → 删除 → 再次生成 → 进入 AI 老师讲解 → 检查语音与高亮同步 → 暂停 → 继续 → 切换页面 → 完成整套讲解。检查报错、卡顿、数据丢失、功能异常。
8. **最终报告**：问题总数 / 已修复 / UI 优化 / 性能优化 / 代码结构优化 / 仍存在的问题 / 暂无法解决的问题及原因 / 最终测试结果 / 整体评价；并按七维打分（UI 设计、用户体验、功能完整度、稳定性、性能、AI 教学能力、产品成熟度，各 100 分），**评分必须客观，不虚高**。

---

## 2. 已完成 vs 未完成

| 项 | 状态 |
|---|---|
| 查证 BoardUI Skill 是否存在 | ✅ 已确认**不存在**（见 3.1） |
| 读 README.md、frontend/lib/api.ts | ✅ 已读 |
| 启动后端并验证 | ✅ `/api/health` → `{"status":"ok","ai_configured":true}` |
| 启动前端并验证 | ✅ `http://127.0.0.1:3000` → HTTP 200 |
| 验证历史数据可读 | ✅ `/api/decks` 正常返回（含「Python 的第一句话：print()」15 页） |
| 四路代码审查子代理 | ❌ 全部 403 额度耗尽失败，**无任何结论** |
| 浏览器实测 UI / 17 步流程 | ❌ 未开始 |
| 问题清单 / 优先级 | ❌ 未产出 |
| 代码修改 / 优化 | ❌ **零改动**（已用 mtime 核实今天未改任何源码） |
| 报告与评分 | ❌ 未产出 |
| 服务进程 | ⚠️ 已被中断（exit 137），当前 3000/8000 无监听 |

失败的子代理分工（可复用这套切分，但需额度恢复或改为主会话串行）：
- `audit-backend-ppt`：backend/app/ppt_builder.py、prompts.py、qc.py、schemas.py、tests
- `audit-cloud-functions`：frontend/functions/*.ts + `.智课 PPT.qoder.site`
- `audit-frontend-ui`：components/*、app/*、globals.css、tailwind.config.js
- `audit-data-layer`：lib/*、backend/app/main.py、db.py、lecture.py、llm.py、tts.py、config.py、依赖

---

## 3. 已核实的关键事实

### 3.1 BoardUI Skill 不存在（重要，必须先告知用户）

查证范围：项目内无 `.qoder` / `.claude` / `skills` / `.agent` 目录；用户级 `C:\Users\Admin\.qoder-cn\skills` 只有 `openwrt-ssh-config`；`plugins` 与 `installed_plugins_v2.json` 无 boardui；`settings.json`、`skill-usage.json` 无提及；`find -iname "*boardui*"` 全盘无结果；`mcp_list` 无 board 相关工具。

**不能假装使用它。** 可用替代（需用户确认）：
- `forge-team:frontend-design-direction`（视觉/交互方向决策）
- `forge-team:frontend-design-implementation`（前端实现与打磨）
- `in-app-browser:skills`（内置浏览器真实验证 UI）

### 3.2 双实现架构（改动时必须两边都考虑）

- **本地**：frontend（Next.js 15 + React 19 + TS + Tailwind，3000）→ `lib/api.ts` → FastAPI（8000）→ SQLite `backend/data/zhike.db` + `backend/data/{id}/`（deck.json + course.pptx）+ `tts_cache`
- **云端（已上线）**：`frontend/functions/*.ts`（Edge Function + 云数据库 decks/lectures + 云 Storage），站点 https://zhike-ppt-gtsvu5458fb.qoder.zone
  构建：`MSYS2_ENV_CONV_EXCL='*' BUILD_TARGET=export NEXT_PUBLIC_API_URL=/functions/v1/app npx next build`（产物 `frontend/out/`）
- 两套实现「同口径」但已出现漂移风险。**只改本地后端不会影响线上**；线上生效需重新构建 + 发布，而用户约束是「仅明说才发布」。
- `lib/api.ts` 默认 `API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"`，本地无 `.env.local`，所以本地前端打本地后端（测试不会污染线上数据）。

### 3.3 接口一览

`GET /api/health`｜`POST /api/generate {prompt}`｜`GET /api/decks`｜`GET /api/decks/{id}`｜`PATCH /api/decks/{id} {title}`（同步重建 PPTX 封面）｜`DELETE /api/decks/{id}`｜`GET /api/decks/{id}/download`｜`POST /api/decks/{id}/lecture {slide_index}`｜`POST /api/tts {text}`

访问模型：**无账户体系、全员游客、课程数据全局共享不隔离**（README 与项目记忆均明确，这是产品设定，不要擅自改成按用户隔离）。但 `lib/api.ts` 仍发送 `X-User-Id`（`lib/user.ts`），与「不隔离」存在语义矛盾——待审查确认是残留还是有意。

### 3.4 文件索引（路径均在 F:\tz 下）

前端页面：`frontend/app/page.tsx`(8.8K 首页)、`app/preview/page.tsx`(17.4K 预览)、`app/layout.tsx`、`app/globals.css`(8.6K)、`tailwind.config.js`(4K)、`app/icon.svg`
组件：`components/SlideView.tsx`(31K 幻灯片渲染+高亮框)、`HistorySection.tsx`(12K)、`LecturePanel.tsx`(8.1K)、`Navbar.tsx`(4.6K)、`GeneratingOverlay.tsx`(3.5K)、`ThemeToggle.tsx`、`Logo.tsx`、`ui/Icon.tsx`、`ui/Modal.tsx`
数据层：`lib/api.ts`(3.65K)、`lib/useLecture.ts`(10.4K 讲解状态机)、`lib/types.ts`、`lib/user.ts`
云端：`functions/pptx.ts`(47K)、`content.ts`(24K)、`routes.ts`(14.5K)、`lecture.ts`(8.8K)、`llm.ts`(4.1K)、`tts.ts`(3.3K)、`types.ts`、`index.ts`；站点描述 `frontend/.智课 PPT.qoder.site`(41.9K)
后端：`backend/app/ppt_builder.py`(39.5K，14 种版式)、`prompts.py`(10K)、`main.py`(8.4K)、`lecture.py`(6.7K)、`db.py`(6.1K)、`schemas.py`(4.5K)、`qc.py`(3.7K)、`llm.py`(2.9K)、`tts.py`(2.4K)、`config.py`(0.8K)
其他：`backend/tests/test_builder.py`(4.1K，不需密钥)、`dev/schema.sql`、`README.md`(6.6K)

### 3.5 环境与工具链（本机实测可用）

- **Python 必须用全路径**：`C:/Users/Admin/AppData/Local/Programs/Python/Python312/python.exe`（3.12.10）。裸 `python` 是 Windows Store 占位别名，静默 exit 49。
- 后端依赖已全局安装：fastapi / uvicorn / pptx / httpx / pydantic / dotenv 全部 OK；**无 openai 包**（后端用 httpx 直连 OpenAI 兼容接口）；**无 .venv**。
- 启动后端：`cd /f/tz/backend && "<上述python>" -m uvicorn app.main:app --host 127.0.0.1 --port 8000`（用 run_in_background）
- 启动前端：`cd /f/tz/frontend && npm run dev`（node_modules 已装，379M）
- `backend/.env` 存在且 `ai_configured=true`；键名：LLM_API_KEY / LLM_BASE_URL / LLM_MODEL / LLM_TIMEOUT / CORS_ORIGINS（TTS 用默认 qwen3-tts-flash + Cherry）。**不要打印或外传密钥值。**
- Node v24.22.1；Shell 是 Git Bash（POSIX，用 `/dev/null` 不是 `NUL`）。
- PDF/图像工具链（需要时临时 npm install）：`pdf-lib` + `@pdf-lib/fontkit` + `pdfjs-dist/legacy/build/pdf.mjs` + `@napi-rs/canvas`；中文字体 `C:/Windows/Fonts/simfang.ttf`（simsun/msyh 是 .ttc 不能直接嵌入）。

**已知坑（来自项目记忆，务必遵守）**
- Next dev 会间歇性 404 `main-app` / `app-pages-internals` 导致点击失效 → 重启 dev + 清 `.next`，**这是环境问题不是产品 bug**，别误报成缺陷。
- 内置浏览器测试：按内容定位元素、防并发点击、后台 tab 用 DOM click、截图需面板可见、transition 需冻结、原生全屏会被拒（产品已有整屏降级）。
- Windows CLI 内联中文会被 ANSI 码页损坏 → 中文载荷写 UTF-8 文件再传。
- 长驻服务用 `run_in_background`；前台命令有超时。

### 3.6 数据现状（不可破坏）

`backend/data/`：3 个课程目录 `0c2e79df9083`、`244ccbd32d23`、`e63355aa4b28`（= 「Python 的第一句话：print()」，15 页，2026-12-09 生成）、`tts_cache/`、`zhike.db`(+`-shm`/`-wal`)
`dev/storage/`：24 个 TTS wav 缓存（约 16M）
重物：`frontend/node_modules` 379M、`frontend/.next` 79M、`backend/data` 28M、`frontend/out` 1.3M

---

## 4. 阻塞与原因

1. **模型额度**：4 个子代理全部 `403 Daily allowance exhausted`（提示需确认按 0.8 倍价格用积分继续）。没有审查结论产出。→ 需额度/积分恢复，或改为主会话串行读码（更省额度但更慢）。
2. **服务已停**：两个后台进程被中断（exit 137），需重新启动才能实测。

---

## 5. 建议续做顺序

1. 先与用户确认 **BoardUI 替代方案**（否则第 5 阶段「UI 修改必须使用 BoardUI Skill」这条硬性要求无法满足）。
2. 主会话串行读码，优先级：`lib/useLecture.ts` + `components/SlideView.tsx`（高亮同步核心）→ `app/preview/page.tsx` → `app/page.tsx` + `HistorySection.tsx` → `backend/app/main.py`/`db.py`/`lecture.py`/`llm.py`/`tts.py` → `ppt_builder.py`/`prompts.py`/`qc.py` → `functions/*`（云端一致性）。
3. 启动前后端，用 `in-app-browser:skills` 走真实流程并留证据（截图 / 控制台 / 网络请求）。
4. 汇总问题清单（P0–P3，每条含描述/原因/影响/方案/优先级）。
5. **改代码前先备份**（本项目**不是 git 仓库**，没有版本回退网）：把 `frontend/app`、`frontend/components`、`frontend/lib`、`frontend/functions`、`backend/app` 复制到 `F:\tz\.backup-src-<日期>`（排除 node_modules/.next/out/data/storage）。
6. 按 P0 → P1 → P2 修复；每改一处回归相关功能；DB 变更给迁移脚本；API 改动保持前后端兼容；本地与云端两套实现同步评估。
7. 跑完整 17 步测试（真实生成 Python print() 课程、下载 PPTX 并用 python-pptx 校验可编辑、讲解/暂停/继续/翻页/高亮）。
8. 出报告 + 七维客观评分。
9. 若改了源码，`deliverables/智课PPT-智能体应用.zip` 需重打（当前包已陈旧，见第 6 节）。

---

## 6. 待用户决策 / 已知遗留

- **BoardUI 未安装**：改用 forge-team 前端设计 Skill + 内置浏览器验证，还是由用户提供 BoardUI 安装包？
- **代码包陈旧**：`deliverables/智课PPT-智能体应用.zip`（12-09 19:38，51 文件 / 解压 443,506 B / 压缩后 135,648 B）与当前工作区有 2 处不一致：`frontend/lib/api.ts`（包内 3,411 B → 现 3,650 B）、`frontend/.智课 PPT.qoder.site`（包内 43,653 B → 现 41,861 B）。按打包规则核对**无缺失文件**。是否重打（覆盖或另存 v2）？
  包小是正常现象：只装源码文本，排除 node_modules/.next/out/data/dev-storage/.env/日志/缓存（脚本 `deliverables/make_zip.py`）。
- **申报表 PDF**：当前可用版本是 `大数据管理学院智课PPT挑战杯申报表.pdf`（= 已填 v9，410,823 B，含彭彬战 + 邵冬梅两位指导教师、页码已真正删除、附件 2 完好）。旧版 v1–v8 与 `.docx` 草稿是否清理？（注意：`已填v6.pdf` 非本会话产出且遮掉了附件 2，`v7` 基于它已作废，都不要提交。）
- **是否发布上线**：默认不发布，需用户明说。
- **挑战杯待办**：第二位高级职称推荐人（邵冬梅 副教授可任，推荐意见栏不在附件 2 表内，需另填签字）；纸质版汇总表学院签字盖章；初赛截止 **2026-12-17 17:00**。

---

## 7. 绝对不可破坏清单（用户明列）

AI 课程生成 / PPT 自动生成 / PPTX 文件下载 / 历史课程保存 / 重命名 / 删除 / 恢复 / AI 老师讲解 / 中文语音播放 / PPT 文字同步高亮 / 上一页下一页 / 暂停与继续讲解。

附加约束：不用假数据替代真实数据；不删除已实现功能；不为视觉效果过度设计；密钥只存 `backend/.env` 与站点 Secrets；「全员游客共享不隔离」是产品设定，不要擅自改成隔离。

---

## 8. 本次会话的其他产出（与产品审查无关，供参考）

- 申报表填写与页码删除已完成（见第 6 节）。
- 项目根目录残留临时目录：`.scratch-fill5`（非本会话创建，未动）、`.scratch-pdf`（空目录、曾被占用）；本会话自建的 `.scratch-fill6/7`、`.scratch-zipcheck` 已清理。