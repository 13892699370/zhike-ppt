# 智课 PPT · 第三阶段第二批 · 批次 0.2 前置任务
# 线上 AI 老师讲稿生成链路专项审查报告

- 审查日期：2026-12-13
- 审查性质：**只读审查**。本轮未修改任何业务代码、未修改数据库、未发布、未调用真实 LLM、未触发线上讲稿生成。
- 审查范围：`F:\tz` 仓库（`frontend/`、`backend/`、`docs/`、`README.md`、`frontend/.智课 PPT.qoder.site`、`frontend/out/`）
- 结论口径：每条结论标注 **已确认 / 部分确认 / 无法确认**，并附文件路径、函数名、关键代码位置与调用关系。凡仓库内无法证明的，一律标注「需要部署配置或线上日志进一步确认」，不以推测代替证据。

---

## 0. 五个核心问题结论（置顶）

### Q1. 线上 AI 老师生成讲稿时，实际调用本地 FastAPI 还是云端 Edge Function？

**结论：已确认 —— 调用云端 Edge Function（`/functions/v1/app`），不是本地 FastAPI。**

证据链（全部来自仓库内已发布产物，可复算）：

| 步骤 | 证据 | 位置 |
|---|---|---|
| 1 | 已发布站点描述记录了发布产物指纹 `publication.indexSha256 = 385fb8e40cd314c35093c757ea24cb45a7bc99fe02c28453b2471432a80ed52d` | `frontend/.智课 PPT.qoder.site`（`publication` 块） |
| 2 | 仓库内构建产物 `frontend/out/index.html` 的 sha256 **完全等于**该指纹（实测 `385fb8e4…ed52d`） | `frontend/out/index.html` |
| 3 | 该 index.html 引用的 chunk 为 `/_next/static/chunks/727-72bd83771d1aae57.js` | `frontend/out/index.html` |
| 4 | 该 chunk 内联了 API 基址：`let s="/functions/v1/app"` | `frontend/out/_next/static/chunks/727-72bd83771d1aae57.js` |
| 5 | 同一 chunk 内含讲稿请求：`POST /api/decks/{id}/lecture`，body `{slide_index}` | 同上 |
| 6 | 仓库文档写明线上构建命令与线上地址：`BUILD_TARGET=export NEXT_PUBLIC_API_URL=/functions/v1/app npx next build`，站点 `https://zhike-ppt-gtsvu5458fb.qoder.zone` | `README.md:116-122` |
| 7 | 云端入口 `Deno.serve` + 平台注入的 `./_qoder/backend.mjs` | `frontend/functions/index.ts` |

补充说明：`frontend/lib/api.ts:3-4` 的默认值是 `http://localhost:8000`，即**只有本地开发**（未设置 `NEXT_PUBLIC_API_URL`）才会走 FastAPI；线上构建时该变量被内联为 `/functions/v1/app`。

**保留项（需部署记录确认）**：站点描述记录的是最后一次发布（描述文件 mtime `2026-12-09 20:31`，`out/` mtime `2026-12-09 20:29`）。线上此刻是否仍在服务这一 release，需要部署记录或线上日志进一步确认。

---

### Q2. `frontend/functions/lecture.ts` 当前是否仍是生产讲稿生成链路的一部分？

**结论：部分确认 —— 代码层面它就是云端讲稿生成的实现；但线上实际部署的函数版本无法从仓库确认。**

已确认部分：

- `frontend/functions/routes.ts:2` `import { generateLecture } from "./lecture.ts";`
- `frontend/functions/routes.ts:278-312`：讲稿路由 `POST /api/decks/{id}/lecture`，缓存未命中时在 `routes.ts:300` 调用 `generateLecture(...)`。
- `frontend/functions/index.ts`：`const handle = application({ db: createDatabaseClient(), storage: createStorageClient() });` → `Deno.serve` → 该路由即云端讲稿入口。
- 路由前缀正则 `^\/(?:functions\/v1\/)?(?:app|app-d[0-9a-f]{32})(\/.*)?$`（`routes.ts:344`）与已发布前端内联的 `/functions/v1/app` 吻合。

无法确认部分（**需要部署配置或线上日志进一步确认**）：

- `frontend/functions/` 下的文件在最后一次发布之后被修改过：`lecture.ts` mtime `2026-12-10 20:07`、`limits.ts` `2026-12-10 19:53`、`llm.ts` `2026-12-10 22:30`、`routes.ts` / `content.ts` `2026-12-10 23:05`；而发布产物 `out/` 与站点描述为 `2026-12-09 20:29/20:31`。
- 仓库不是 Git 仓库（无 `.git`），无历史版本可比对；站点描述中**没有**函数版本指纹（只有 `artifactSha256` / `indexSha256` / `releaseId` / `deploymentId`）。
- 因此「线上正在运行的 `lecture.ts` 是否等于仓库当前文件」**无法从仓库确认**。

---

### Q3. 本地批次 0.1 的 target 修复，是否已经覆盖线上用户实际使用的讲稿生成链路？

**结论：已确认 —— 未覆盖。批次 0.1 的 target 修复只存在于本地 Python 链路，线上链路未同步。**

证据：

| 事实 | 证据 |
|---|---|
| 批次 0.1 改的是 `backend/app/lecture.py` | `backend/app/lecture.py` mtime `2026-12-11 12:54`；函数 `allowed_targets`（`lecture.py:55-186`）与 `generate_lecture`（`lecture.py:231-284`）为修复后实现（空 refs 提前返回 `:234-238`；无效 target 丢弃并 `logger.warning` `:263-271`） |
| 云端实现未被修改 | `frontend/functions/lecture.ts` mtime `2026-12-10 20:07`，早于批次 0.1；`allowedTargets`（`lecture.ts:43-88`）仍是修复前逻辑；`lecture.ts:220` 仍是无声改写 |
| 线上走云端 | 见 Q1 |
| 批次 0.1 未改动任何 `.ts`/`.tsx` | 审计期内 `frontend/` 下无文件在 `2026-12-11` 之后被修改（`frontend/app`、`components`、`lib`、`functions` 最新 mtime 为 `2026-12-10 23:19`） |

结论：线上用户使用的讲稿生成链路**不包含**批次 0.1 的 target 修复。

---

### Q4. 线上讲稿生成、缓存存储、前端读取、PPT 高亮是否属于同一套一致的数据链路？

**结论：部分确认 —— 传输链路是同一套（云端闭环），但语义不一致，且与质检链路不同源。**

已确认（同一套链路）：

- 课件数据：云端 `decks.slides_json`（`routes.ts:281` `JSON.parse(String(row.slides_json))`）→ 讲稿生成与前端渲染读的是**同一份** slides JSON。
- 讲稿缓存：云端 `lectures` 表（`routes.ts:289-291` 读、`:305-310` 写），前端 `frontend/lib/useLecture.ts:239-245` 读回并写入客户端 `scriptCache`。
- 高亮：前端用讲稿段的 `target` 去真实 DOM 找元素（`frontend/components/SlideView.tsx:798-805`），元素来自同一份 slides 的渲染结果。

不一致（语义层）：

- **target 真值不一致**：云端 `allowedTargets`（`lecture.ts:43-88`）与 `SlideView` 实际渲染条件（`SlideView.tsx:171-185`、`:280-669`、`:671-715`）存在多处多报/少报，详见第 8 节对照表与第 10 节风险清单。
- **与质检链路不同源**：批次 0/0.1 的质检读本地 SQLite（`backend/app/db.py:240-247` `list_lectures`），线上讲稿在云数据库；云端**没有任何 QC 端点**（`routes.ts:114-338` 全部路由为 health / decks / generate / deck / download / lecture / tts）。因此线上讲稿**完全没有质检覆盖**。
- **已发布前端与当前源码不一致**：已发布 bundle 中 `AbortController` 出现 0 次、无 `/api/jobs`、无 `task_id`；当前源码 `frontend/lib/api.ts:118-135` 有 120 s 超时与取消合并、`components/GeneratingOverlay.tsx:70-93` 有任务轮询与取消。说明线上跑的是较旧前端。

---

### Q5. 如果现在进行比赛现场演示，是否存在 AI 老师讲解内容与 PPT 高亮元素不对应的风险？

**结论：部分确认 —— 存在真实风险，且风险来源明确；但是否必然发生取决于线上函数版本与具体课件数据。**

风险成立的条件与证据：

1. **云端多报 ref → 高亮框凭空消失**（若线上函数与仓库一致）。例：
   - `code` / `result` / `summary` 版式：云端无条件 `refs.push("note")`（`lecture.ts:86`），但 `SlideView` 这三个分支**不渲染 note**（`SlideView.tsx:362-391`、`:393-423`、`:611-627`）。
   - 封面：云端同时 push `tagline` 与 `subtitle`（`lecture.ts:46-48`），DOM 只渲染一个且 ref 由 `slide.tagline ? "tagline" : "subtitle"` 决定（`SlideView.tsx:177-185`）。
   - `case`：云端 scenario 与 example 都 push（`lecture.ts:50-51`），DOM 是 `scenario ? … : (example && !code ? … : null)`（`SlideView.tsx:428-444`）。
   - 任意版式携带 `code` 字段：云端无条件 push `code`/`output`（`lecture.ts:82-85`），但只有 `code`/`result`/`case` 分支渲染代码块。
   - 命中后前端 `querySelector` 找不到元素 → `setBox(null)`（`SlideView.tsx:798-803`），**语音继续、高亮消失、无任何报错**。
2. **补漏会把不存在的 ref 也补成讲稿段**（`lecture.ts:225-235`）：只要 ref 在云端 allowed 集合里，就会生成兜底讲稿段并写入缓存，播放时必然无高亮。
3. **无效 target 被静默改写**（`lecture.ts:220`）：讲稿内容与高亮元素可能完全无关，且云端无任何日志。
4. **已发布前端无超时/取消**：已发布 bundle 中讲稿请求函数为 `async function h(e,t)`（无 signal 参数），全 bundle `AbortController` 计数为 0。云端 LLM 超时默认 180 s（`functions/llm.ts:33`）且最多 4 次尝试（`llm.ts:105`），期间界面停留在「正在准备讲稿…」（`components/LecturePanel.tsx:10`），无法取消。
5. **云端非对象 segment 直接抛错**（`lecture.ts:212-215`），而 `routes.ts:301-304` 只捕获 `LLMError` → 整页讲解 500 失败。

无法确认部分（**需要部署配置或线上日志进一步确认**）：线上函数版本、线上 Secrets 中模型配置、线上 `lectures` 表中既有缓存的 target 分布。

---

## 1. 审查范围

| 项 | 内容 |
|---|---|
| 仓库根 | `F:\tz`（非 Git 仓库，无版本历史可读） |
| 前端源码 | `frontend/app`、`frontend/components`、`frontend/lib`、`frontend/functions` |
| 前端构建产物 | `frontend/out`（静态导出，mtime `2026-12-09 20:29`） |
| 站点描述 | `frontend/.智课 PPT.qoder.site`（mtime `2026-12-09 20:31`） |
| 后端源码 | `backend/app`（FastAPI + SQLite） |
| 配置 | `README.md`、`frontend/next.config.mjs`、`frontend/package.json`、`backend/.env`（仅读取变量名）、`backend/.env.example` |
| 部署配置 | **仓库内不存在** vercel.json / netlify.toml / Dockerfile / docker-compose / render.yaml / fly.toml / Procfile / railway.json / supabase 目录 / 任何 `.yml`/`.yaml`（已全仓库查找，结果为空） |
| 未纳入 | 未打开本地 SQLite（避免 `-shm` 副作用）；未调用任何线上接口；未读取任何密钥值 |

---

## 2. 用户操作入口

| 入口 | 位置 | 触发动作 |
|---|---|---|
| 预览页工具栏「AI 老师讲解 / 退出讲解」 | `frontend/app/preview/page.tsx:244` | `lectureActive ? lecture.stop() : lecture.start(index)` |
| 右侧面板「开始讲解」 | `frontend/app/preview/page.tsx:415` | `lecture.start(index)` |
| 讲解面板「开始/暂停/继续/上一页/下一页/重新讲解本页/结束」 | `frontend/components/LecturePanel.tsx:131-168` | 透传 `useLecture` 的 `start/pause/resume/playPage/stop` |
| 自动翻页讲解 | `frontend/lib/useLecture.ts:265-283`（`advance` → `playPage(pageIndex+1)`） | 每页讲完自动进入下一页 |
| 首页 | `frontend/app/page.tsx` | **无**讲解入口（grep「讲解 / lecture」无命中），仅生成与历史课程 |

关键行为：

- 进入预览页**不会**自动生成讲稿；讲稿只在用户点击讲解后按页懒加载（`useLecture.ts:232-263`）。
- 「重新讲解本页」只重放客户端缓存，不请求服务端（`useLecture.ts:344-346` → `playPage` 命中 `scriptCache`，`:239-245`）。
- 「重新生成一份」会生成**新的 deck id** 并跳转（`preview/page.tsx:167-192`），旧课件讲稿缓存不会被刷新；切换 deck 时客户端 `scriptCache` 被清空（`useLecture.ts:390-397`）。

---

## 3. 前端请求链路

```
用户点击「开始讲解」
  └─ frontend/app/preview/page.tsx:244 / :415  → lecture.start(index)
      └─ frontend/lib/useLecture.ts:286-291  start()
          └─ useLecture.ts:232-263  playPage(i)
              ├─ useLecture.ts:239  scriptCache.current.get(i)         ← 客户端缓存命中则不发请求
              └─ useLecture.ts:244  fetchLecture(deckId, i, ctrl.signal)
                  └─ frontend/lib/api.ts:118-135  POST {API_BASE}/api/decks/{id}/lecture
                      body {"slide_index": i}，signal = AbortSignal.any([用户取消, 120 s 超时])
                      └─ 响应 {slide_index, segments:[{text,target}]}（api.ts:133-134）
              └─ useLecture.ts:258-260  patch({segments}) → playSegment(0)
                  └─ useLecture.ts:142-229  playSegment(i)
                      ├─ 语音开：api.ts:137-144  POST {API_BASE}/api/tts {text}（25 s 超时）→ Audio 播放
                      │     失败 → useLecture.ts:207-210 / :221-226  降级浏览器 speechSynthesis
                      └─ 静音：仍请求 TTS 探测真实时长（:152-186）
高亮
  └─ useLecture.ts:399-402  highlight = active && (playing|paused) ? segments[segIndex].target : null
      └─ preview/page.tsx:323-331  <SlideView highlight={lecture.highlight} …>
          └─ components/SlideView.tsx:793-806
              target = innerRef.querySelector(`[data-lecture-ref="${highlight}"]`)
              找不到 → setBox(null)（高亮静默消失）
```

`API_BASE` 来源：`frontend/lib/api.ts:3-4` = `process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000"`，**构建期内联**。

- 线上构建：`NEXT_PUBLIC_API_URL=/functions/v1/app`（`README.md:120`），已发布 bundle 实测内联值一致。
- 本地开发：未设置该变量 → `http://localhost:8000` → 本地 FastAPI。
- 仓库内**不存在** `frontend/.env.local`（`.gitignore` 忽略它，且全仓库查找无此文件），因此线上取值只能来自构建环境。

---

## 4. 本地 FastAPI 链路

```
POST /api/decks/{deck_id}/lecture
  └─ backend/app/main.py:318-338  lecture()
      ├─ :320  _get_deck_row(deck_id)                     → backend/app/db.py  decks 表
      ├─ :322-323  slide_index >= len(slides) → 404
      ├─ :325-327  db.get_lecture(deck_id, slide_index)   → backend/app/db.py:223-229
      │            命中即返回（注意：空数组为 falsy → 视为未命中）
      ├─ :329-332  Slide.model_validate(slides[i])；取 prev/next title
      ├─ :334  await generate_lecture(title, audience, slide, prev_title, next_title)
      │        └─ backend/app/lecture.py:231-284
      │            ├─ :233-238  refs 为空 → 记 warning 并 return []（不调用 LLM）
      │            ├─ :240-246  组装 user prompt，refs 以 JSON 列出
      │            ├─ :246  chat_json(LECTURE_SYSTEM, user, purpose="lecture")
      │            │        └─ backend/app/llm.py:49-198（httpx，temperature 0.4，
      │            │           response_format json_object，最多 4 次尝试，180 s 超时）
      │            ├─ :252-266  逐段清洗：非 dict 丢弃；空文本丢弃；
      │            │            target 不在 allowed → 丢弃（不改写）
      │            ├─ :267-271  logger.warning("页面《%s》丢弃 %d 段无效 target：%s")
      │            ├─ :272-273  全空 → 用 _fallback_segment(default_target)
      │            └─ :275-283  补漏：缺失 ref 生成兜底段，插在结尾小结之前
      └─ :337  db.save_lecture(deck_id, slide_index, segments)  → db.py:232-237
                 INSERT OR REPLACE INTO lectures（单语句）
```

- 请求模型：`backend/app/schemas.py:267-268` `slide_index: int = Field(ge=0, le=30)`（与云端 0..30 校验一致）。
- 响应模型：`schemas.py:276-278` `LectureResponse{slide_index, segments:[{text,target}]}`。
- target 真值来源：`backend/app/lecture.py:55-186` `allowed_targets()`，注释明确「严格镜像 frontend/components/SlideView.tsx 实际渲染出的 data-lecture-ref」。
- 存储：`backend/app/db.py:59` `lectures(deck_id, slide_index, segments_json, created_at, PRIMARY KEY(deck_id, slide_index))`，**无版本字段**。
- 配置：`backend/app/config.py:12-31`（`LLM_API_KEY` / `LLM_BASE_URL` / `LLM_MODEL` / `LLM_TIMEOUT` / `TTS_MODEL` / `TTS_VOICE` / `LLM_THINKING` / `GENERATE_*` / `CORS_ORIGINS`）；`backend/.env` 实际存在，变量名为 `LLM_API_KEY`、`LLM_BASE_URL`、`LLM_MODEL`、`LLM_TIMEOUT`、`CORS_ORIGINS`（**仅读取变量名，未读取取值**）。
- 鉴权：无（与云端一致，全员游客共享）。

---

## 5. 云端 Edge Function 链路

```
POST /functions/v1/app/api/decks/{id}/lecture
  └─ frontend/functions/index.ts
      Deno.serve → createSiteContext(request) → application({db: createDatabaseClient(), storage: createStorageClient()})
      （./_qoder/backend.mjs、./_qoder/storage.mjs 为平台注入，仓库内不存在该目录）
      └─ frontend/functions/routes.ts:341-346  前缀正则 → path
          └─ routes.ts:278-312  讲稿路由
              ├─ :280  getRow(id)                     → routes.ts:94-99  db.from("decks").select("*")
              ├─ :281  slides = JSON.parse(row.slides_json)   ← 无 schema 校验（as Slide[]）
              ├─ :282-287  readJson；index 必须为整数且 0..30；index >= slides.length → 404
              ├─ :289-294  缓存命中：db.from("lectures").select("segments_json")
              │            .eq("deck_id").eq("slide_index").limit(1) → 直接返回（含空数组）
              ├─ :296-297  prevTitle / nextTitle
              ├─ :300  generateLecture(title, audience, slides[index], prevTitle, nextTitle, chatJson)
              │        └─ frontend/functions/lecture.ts:192-236
              │            ├─ :200  refs = allowedTargets(slide)      ← lecture.ts:43-88（修复前逻辑）
              │            ├─ :201-205  组装 user prompt（slideDumpJson + refs 列表）
              │            ├─ :206  await chat(...)                   → functions/llm.ts:75-181
              │            ├─ :212-221  逐段清洗：非对象 → throw（:213-215）；
              │            │            target 不在 allowed → 静默改写为 defaultTarget（:220）
              │            │            文本截断 200 字（:220）
              │            ├─ :222-224  全空 → fallbackSegment(defaultTarget)
              │            └─ :225-235  补漏：缺失 ref 生成兜底段，插在结尾小结之前
              ├─ :301-304  仅捕获 LLMError → 503；其他异常继续上抛 → errorResponse → 500
              └─ :305-310  写缓存：先 DELETE 再 INSERT（两条语句，非原子）
```

云端路由全量（`routes.ts:114-338`）：`GET /api/health`、`GET /api/decks`、`POST /api/generate`、`GET|PATCH|DELETE /api/decks/{id}`、`GET /api/decks/{id}/download`、`POST /api/decks/{id}/lecture`、`POST /api/tts`。
**不存在**：`/api/jobs/{id}`、`/api/jobs/{id}/cancel`、`/api/perf`、`/api/decks/{id}/qc`、`/api/qc/{id}`（grep `qc` 在 `routes.ts` 中 0 命中）。

- 鉴权：无。`routes.ts:38` `const GUEST_OWNER = "guest";`，讲稿路由未做任何归属校验。
- 删除课件会连带删除讲稿：`routes.ts:243` `db.from("lectures").delete().eq("deck_id", id)`。
- LLM 配置：`frontend/functions/llm.ts:16-26` `env()` 读 `Deno.env` 或 `process.env`；`llm.ts:28-37` 默认 `LLM_BASE_URL=https://ws-f7y4d028kppsnkh4.cn-beijing.maas.aliyuncs.com/compatible-mode/v1`、`LLM_MODEL=deepseek-v4.1-flash`、`LLM_TIMEOUT=180`、`TTS_MODEL=qwen3-tts-flash`、`TTS_VOICE=Cherry`；密钥来自站点 Secrets（`README.md:121`）。
- 讲稿无日志：`lecture.ts` 全文无 logger；`routes.ts` 无请求日志。

---

## 6. 讲稿缓存读写链路

| 环节 | 本地 FastAPI | 云端 Edge Function |
|---|---|---|
| 读 | `backend/app/db.py:223-229` `SELECT segments_json FROM lectures WHERE deck_id=? AND slide_index=?` | `routes.ts:289-291` `db.from("lectures").select("segments_json").eq("deck_id").eq("slide_index").limit(1)` |
| 命中语义 | `main.py:326` `if cached:` —— **空数组视为未命中**，会重新生成 | `routes.ts:292` `if (cached.length)` —— 命中即返回，**空数组也会被返回** |
| 写 | `db.py:232-237` `INSERT OR REPLACE`（单语句） | `routes.ts:305-310` 先 `delete()` 再 `insert()`（两条语句） |
| 写入时机 | 生成成功后（`main.py:337`） | 生成成功后（`routes.ts:305-310`） |
| 版本字段 | 无（`db.py:59` 表结构无版本列） | 无（`routes.ts:307-309` 仅 `deck_id/slide_index/segments_json/created_at`） |
| 失效入口 | 无接口；删除课件级联删除（`main.py:221-228` 删目录 + `db.delete_deck`） | 无接口；删除课件级联删除（`routes.ts:243`） |
| 客户端缓存 | `frontend/lib/useLecture.ts:53` `scriptCache`，切换 deck 时清空（`:390-397`） | 同（同一份前端代码） |
| 质检读取 | `backend/app/db.py:240-247` `list_lectures`（批次 0.1 使用） | 无对应端点 |

要点：**两端都没有讲稿版本号，也没有「重新生成本页讲稿」的接口**。修复 target 规则后，历史缓存不会自动失效。

---

## 7. 线上部署配置分析

| 项 | 仓库内证据 | 结论 |
|---|---|---|
| 部署平台 | `frontend/.智课 PPT.qoder.site`（Qoder Sites 描述，含 `publication` 块） | 已确认平台类型 |
| 发布指纹 | `publication.actionId=3c75bd4a-…`、`projectId=01a25a17-…`、`siteId=01a25a17-…`、`deploymentId=01a25ac8-…`、`releaseId=01a25ac9-…`、`artifactSha256=45edc26c…`、`indexSha256=385fb8e4…` | 已确认；`indexSha256` 与本地 `out/index.html` 实测一致 |
| 前端 API 基址 | 已发布 chunk 内联 `/functions/v1/app` | 已确认 |
| 构建命令 | `README.md:120`：`MSYS2_ENV_CONV_EXCL='*' BUILD_TARGET=export NEXT_PUBLIC_API_URL=/functions/v1/app npx next build` | 已确认（文档口径）；`frontend/package.json` 的 `build` 脚本本身不含 `BUILD_TARGET`，需外部注入 |
| 静态导出开关 | `frontend/next.config.mjs`：`const isExport = process.env.BUILD_TARGET === "export"` → `output:"export"`, `distDir:"out"` | 已确认 |
| 线上地址 | `README.md:122`、`deliverables/make_pdf.py:439,714`、`deliverables/make_zip.py:9`：`https://zhike-ppt-gtsvu5458fb.qoder.zone` | 已确认（文档口径） |
| 函数运行时 | `frontend/functions/index.ts`：`Deno.serve` + `./_qoder/backend.mjs` / `./_qoder/storage.mjs` | 已确认形态；**平台注入模块不在仓库内** |
| Secrets | `README.md:121`「密钥仅通过站点 Secrets 注入（`LLM_API_KEY`）」；站点描述内**无**任何密钥/后端配置字段 | 变量用途已确认；**线上实际是否配置、取值为何，无法从仓库确认** |
| 函数部署版本 | 站点描述无函数指纹；`functions/` 在发布后被修改 | **无法确认** |
| 独立后端部署 | 仓库内无任何容器/平台部署配置；`backend/` 无 Dockerfile/Procfile | 本地 FastAPI **未见**线上部署证据 |

---

## 8. 本地与云端逐项差异（target 与讲稿生成口径）

「DOM 真值」列以 `frontend/components/SlideView.tsx` 实际渲染条件为准（已发布 bundle 的 ref 渲染条件与当前源码逐条比对一致，见第 11 节校验说明）。

| # | 对照项 | 本地 Python（`backend/app/lecture.py`） | 云端 TypeScript（`frontend/functions/lecture.ts`） | 是否一致 |
|---|---|---|---|---|
| 1 | target 计算总口径 | `allowed_targets()` `:55-186`，按版式逐分支镜像 SlideView，注释明确「唯一真值来源」 | `allowedTargets()` `:43-88`，按「字段是否存在」+ `limits.ts` 上限拼接，不区分版式渲染条件 | **不一致** |
| 2 | 封面 title 回退 | 封面无条件 `refs=["title"]`（`:70-71`），对应 DOM `{slide.title \|\| deckTitle}`（`SlideView.tsx:171-176`） | `refs = slide.title.trim() ? ["title"] : []`（`:44`）——封面 title 为空时**少报** `title`，而 DOM 仍渲染（回退 deckTitle） | **不一致** |
| 3 | tagline / subtitle 互斥 | `if tagline → tagline；elif subtitle → subtitle`（`:72-75`），与 DOM `data-lecture-ref={slide.tagline ? "tagline" : "subtitle"}`（`SlideView.tsx:179`）一致 | `if (slide.tagline) push("tagline"); if (slide.subtitle) push("subtitle");`（`:46-48`）——两者同时存在时**多报** `subtitle` | **不一致** |
| 4 | points 上限 | 按版式取 DOM 切片：intro 3、objectives 4、concept 4、code items 6、result 4、case 4、summary 6、exercise 4、默认 5（`:83/89/99/110/124/137/177/181/49`） | `POINT_CAPS[layout] ?? 5`（`limits.ts:4-19`）：code=3、bullets=5、compare/flow/mistakes/answer=0 | **不一致**：code 无 steps 时 DOM 渲染 6 条 point，云端只报 3 条（少报）；compare/flow/mistakes/answer 结构化数据为空时 DOM `break` 回退渲染 5 条 point + note（`SlideView.tsx:476/514/552/583` → `:654-667`），云端报 0 条 |
| 5 | steps 上限 | code 分支 `items = steps if steps else points`，前缀随来源切换，上限 6（`:108-110`）；flow 用 `step-` 上限 5（`:154`） | `STEP_CAPS = { code: 6 }`（`limits.ts:21`）+ flow `FLOW_CAP=5`（`limits.ts:25`、`:65-68`） | **一致**（前缀规则也一致：code 有 steps 用 `step-`，否则 `point-`） |
| 6 | scenario | 仅 `intro`（`:81-82`）与 `case`（`:129-130`）分支按条件加入 | `if (slide.scenario) refs.push("scenario")`（`:50`）——**任意版式**只要字段存在就报 | **不一致**（如 compare/flow/mistakes/answer/result/summary 携带 scenario 时多报） |
| 7 | example | `concept`（`:97-98`）无条件；`case` 仅在「无 scenario 且无 code」时（`:131-132`） | `if (slide.example) refs.push("example")`（`:51`）——任意版式 | **不一致** |
| 8 | explanation | 仅 `concept`（`:95-96`）、`code`（`:105-106`）、`result`（`:122-123`）、`flow`（`:152-153`） | `if (slide.explanation) refs.push("explanation")`（`:52`）——任意版式 | **不一致** |
| 9 | note | 除 `code`（`:104-115`）、`result`（`:117-125`）、`summary`（`:176-178`）外按条件加入 | `if (slide.note) refs.push("note")`（`:86`）——任意版式 | **不一致**（code/result/summary 多报 note） |
| 10 | code / output | 仅 `code`（`:111-114`）、`result`（`:118-121`）、`case`（`:133-136`）分支 | `if (slide.code) { push("code"); if (output) push("output"); }`（`:82-85`）——任意版式 | **不一致** |
| 11 | 无效 target 处理 | **丢弃**该段并 `logger.warning`（`:263-271`），注释说明「改写会让高亮指向与讲稿无关的元素」 | **静默改写**为 `defaultTarget`：`target: allowed.has(target) ? target : defaultTarget`（`:220`），无日志 | **不一致** |
| 12 | 自动补漏 | 缺失 ref（除 title）生成 `_fallback_segment`，插在结尾段之前（`:275-283`） | 同样算法（`:225-235`），但因 allowed 集合本身错误，会把**不存在的 ref** 也补成讲稿段 | **算法一致、输入集合不一致** |
| 13 | 空页面处理 | `refs` 为空 → warning + `return []`，**不调用 LLM**（`:234-238`） | 无提前返回；`defaultTarget = refs.length ? refs[0] : "title"`（`:210`），仍调用 LLM，且可能产出 DOM 中不存在的 `title` | **不一致** |
| 14 | 缓存写入 | `INSERT OR REPLACE` 单语句（`db.py:232-237`）；空数组写入后下次读被当作未命中（`main.py:326`） | `DELETE` + `INSERT` 两条语句（`routes.ts:305-310`）；空数组命中即返回（`routes.ts:292-294`） | **不一致** |
| 15 | 非对象 segment | 丢弃并计入 warning（`:253-254`、`:267-271`） | `throw new Error("segment: expected an object")`（`:213-215`）→ `routes.ts:301-304` 不捕获 → 500 | **不一致** |
| 16 | 文本/目标类型归一 | `text = str(seg.get("text",""))`；`target` 非字符串视为空 → 丢弃（`:256-265`） | `pyStr()` 把任意值转字符串（`:186-190`、`:217-218`），非字符串 target 可能被改写 | **不一致** |
| 17 | 段数与长度上限 | `segments[:16]`、`text[:200]`、返回 `clean[:16]`（`:252/266/284`） | `segments.slice(0,16)`、`text.slice(0,200)`、`clean.slice(0,16)`（`:212/220/236`） | 一致 |
| 18 | 日志与可观测性 | `logger = logging.getLogger("zhike.lecture")`（`:10`），丢弃/空页面均有 warning | 无任何日志 | **不一致** |
| 19 | 模型与超时默认值 | `config.py:13-17`：base `https://api.deepseek.com/v1`、model `deepseek-chat`、timeout 180 | `llm.ts:31-33`：base `https://ws-f7y4d028kppsnkh4.cn-beijing.maas.aliyuncs.com/compatible-mode/v1`、model `deepseek-v4.1-flash`、timeout 180 | **默认值不一致**；线上实际取值需查站点 Secrets |
| 20 | 推理开关粒度 | 支持按任务覆盖 `LLM_THINKING_<PURPOSE>`（`config.py:38-45`），讲稿用 `purpose="lecture"`（`lecture.py:246`） | 仅全局 `LLM_THINKING`（`llm.ts:45-48`），`chatJson(system, user)` 无 purpose 参数 | **不一致** |
| 21 | 请求参数校验 | `slide_index: int = Field(ge=0, le=30)`（`schemas.py:267-268`）+ 越界 404（`main.py:322-323`） | 整数且 0..30（`routes.ts:284-286`）+ 越界 404（`:287`） | 一致 |
| 22 | slides 数据校验 | `Slide.model_validate(slides[i])`（`main.py:330`），不合法 → 500 | `JSON.parse(...) as Slide[]`（`routes.ts:281`），**无运行时校验** | **不一致** |
| 23 | 鉴权 | 无 | 无（`GUEST_OWNER`，`routes.ts:38`） | 一致（同为全员游客共享） |
| 24 | 质检端点 | 有：`POST /api/decks/{id}/qc`、`GET /api/qc/{report_id}`（`main.py:245-315`） | 无 | **不一致** |

---

## 9. 完整调用流程图（Mermaid）

```mermaid
flowchart TD
    subgraph U["用户操作"]
        U1["预览页工具栏 / 右侧面板<br/>preview/page.tsx:244 / :415"]
    end

    subgraph FE["前端（同一份代码，两种 API_BASE）"]
        F1["useLecture.start → playPage(i)<br/>lib/useLecture.ts:286-291 / :232-263"]
        F2{"客户端 scriptCache 命中?<br/>useLecture.ts:239"}
        F3["fetchLecture → POST {API_BASE}/api/decks/{id}/lecture<br/>lib/api.ts:118-135"]
        F4["patch(segments) → playSegment(0)<br/>useLecture.ts:258-260 / :142-229"]
        F5["highlight = segments[segIndex].target<br/>useLecture.ts:399-402"]
        F6["SlideView: querySelector([data-lecture-ref=target])<br/>components/SlideView.tsx:798-805"]
        F7["找不到元素 → setBox(null)<br/>高亮静默消失（无报错）"]
        F8["POST {API_BASE}/api/tts<br/>lib/api.ts:137-144"]
        F9["TTS 失败 → 浏览器 speechSynthesis 降级<br/>useLecture.ts:207-210 / :221-226"]
    end

    subgraph LOCAL["本地开发链路（API_BASE=http://localhost:8000）"]
        L1["FastAPI lecture()<br/>backend/app/main.py:318-338"]
        L2{"SQLite lectures 命中?<br/>main.py:325-327 / db.py:223-229<br/>空数组视为未命中"}
        L3["generate_lecture()<br/>backend/app/lecture.py:231-284"]
        L4["allowed_targets() 镜像 SlideView<br/>lecture.py:55-186"]
        L5{"refs 为空?"}
        L6["warning + return []（不调用 LLM）<br/>lecture.py:234-238"]
        L7["chat_json(purpose=lecture)<br/>backend/app/llm.py:49-198"]
        L8["丢弃无效 target + warning<br/>lecture.py:263-271"]
        L9["补漏插在结尾段之前<br/>lecture.py:275-283"]
        L10["INSERT OR REPLACE lectures<br/>db.py:232-237"]
        L11["本地质检（批次 0/0.1）读同一 SQLite<br/>db.py:240-247 / main.py:245-315"]
    end

    subgraph CLOUD["线上生产链路（API_BASE=/functions/v1/app）"]
        C0["已发布产物内联 API_BASE<br/>out/_next/static/chunks/727-*.js<br/>（index.html sha256 = 站点描述 indexSha256）"]
        C1["Edge Function: routes.ts:278-312"]
        C2{"云数据库 lectures 命中?<br/>routes.ts:289-294<br/>空数组也会返回"}
        C3["generateLecture()<br/>functions/lecture.ts:192-236"]
        C4["allowedTargets()（修复前逻辑）<br/>lecture.ts:43-88"]
        C5["chatJson()<br/>functions/llm.ts:75-181<br/>默认 180s，最多 4 次尝试"]
        C6["无效 target 静默改写为 defaultTarget<br/>lecture.ts:220（无日志）"]
        C7["补漏（可能补入 DOM 不存在的 ref）<br/>lecture.ts:225-235"]
        C8["DELETE + INSERT（非原子）<br/>routes.ts:305-310"]
        C9["非 LLMError 异常 → 500<br/>routes.ts:301-304"]
        C10["云端无 QC / jobs / perf 端点<br/>routes.ts:114-338"]
    end

    subgraph TBD["待确认（需要部署配置或线上日志）"]
        T1["线上 Edge Function 实际版本<br/>（functions/ 在 2026-12-09 发布后被修改）"]
        T2["站点 Secrets 变量与取值<br/>（仅 README 说明用途）"]
        T3["线上 lectures 既有缓存的 target 分布"]
        T4["线上是否仍服务 2026-12-09 release"]
    end

    U1 --> F1 --> F2
    F2 -- "命中" --> F4
    F2 -- "未命中" --> F3
    F3 -- "本地开发" --> L1
    F3 -- "线上（已发布产物）" --> C0 --> C1
    L1 --> L2
    L2 -- "命中" --> F4
    L2 -- "未命中" --> L3 --> L4 --> L5
    L5 -- "是" --> L6 --> L10
    L5 -- "否" --> L7 --> L8 --> L9 --> L10 --> F4
    L11 -. "同一数据源" .-> L10
    C1 --> C2
    C2 -- "命中" --> F4
    C2 -- "未命中" --> C3 --> C4 --> C5 --> C6 --> C7 --> C8 --> F4
    C3 -- "非对象 segment / 未捕获异常" --> C9
    C10 -. "线上无质检覆盖" .-> C8
    F4 --> F8
    F8 -- "失败" --> F9
    F4 --> F5 --> F6
    F6 -- "元素不存在" --> F7
    T1 -.-> C3
    T2 -.-> C5
    T3 -.-> C2
    T4 -.-> C0
```

---

## 10. 风险清单

### P0（直接影响比赛现场演示）

| 编号 | 风险 | 代码证据 | 后果 |
|---|---|---|---|
| P0-1 | 云端 `allowedTargets` 多报 DOM 中不存在的 ref | 云端 `lecture.ts:50-52`（scenario/example/explanation 无条件）、`:86`（note 无条件）、`:46-48`（tagline+subtitle 都报）、`:82-85`（code/output 任意版式）；DOM 真值 `SlideView.tsx:177-185`、`:362-391`（code 无 note）、`:393-423`（result 无 note）、`:611-627`（summary 无 note）、`:428-444`（case 二选一）、`:474-509`（compare 不渲染 scenario/example/explanation） | 讲稿段指向不存在元素 → `SlideView.tsx:798-803` `setBox(null)` → **语音继续、高亮消失、无报错** |
| P0-2 | 云端无效 target 静默改写 | `lecture.ts:220` `target: allowed.has(target) ? target : defaultTarget` | 讲稿内容与高亮元素无关；无日志，线上无法定位 |
| P0-3 | 线上链路未包含批次 0.1 的 target 修复 | 线上走 `functions/lecture.ts`（Q1）；该文件 mtime `2026-12-10 20:07`，批次 0.1 只改 `backend/app/lecture.py`（mtime `2026-12-11 12:54`） | 修复效果在线上为零 |
| P0-4 | 补漏会把不存在的 ref 写成讲稿段并入库 | `lecture.ts:225-235`（`missing` 来自错误的 allowed 集合）+ `routes.ts:305-310` 写缓存 | 每次播放都必然出现「有声音无高亮」的段落，且被缓存固化 |

### P1（影响可用性与可诊断性）

| 编号 | 风险 | 代码证据 | 后果 |
|---|---|---|---|
| P1-1 | 云端少报 ref → 知识点漏讲 | `limits.ts:10` `code: 3` vs DOM `SlideView.tsx:376` `items.slice(0, 6)`；`limits.ts:13-17` compare/flow/mistakes/answer=0 vs DOM `break` 回退 `SlideView.tsx:654-667`（5 条 point + note） | 讲稿不覆盖这些元素，补漏也不会补（不在 allowed 内） |
| P1-2 | 云端非对象 segment 直接抛错 | `lecture.ts:213-215` `throw new Error("segment: expected an object")`；`routes.ts:301-304` 仅捕获 `LLMError` | LLM 返回异常结构时整页讲解 500；本地是丢弃 + warning（`lecture.py:253-254`） |
| P1-3 | 云端空 refs 仍调用 LLM | `lecture.ts:200-210`（无提前返回，`defaultTarget` 兜底为 `"title"`） | 可能生成指向不存在元素的讲稿并写入缓存 |
| P1-4 | 云端缓存写入非原子 | `routes.ts:305-310`（先 `delete` 再 `insert`） | 中间失败会丢缓存；本地为单语句 `INSERT OR REPLACE`（`db.py:235`） |
| P1-5 | 已发布前端讲稿请求无超时/取消 | 已发布 bundle：`async function h(e,t)` 无 signal 参数；全 bundle `AbortController` 计数 0；当前源码 `lib/api.ts:123-127` 才有 120 s 超时合并 | 云端 LLM 最长 180 s × 最多 4 次尝试期间，界面停在「正在准备讲稿…」（`LecturePanel.tsx:10`），无法取消 |
| P1-6 | 云端无任何日志 | `functions/lecture.ts` 无 logger；`routes.ts` 无请求日志；本地有 `lecture.py:10/237/268` | 线上问题不可诊断 |
| P1-7 | 本地空讲稿导致前端卡死 | `lecture.py:234-238` 返回 `[]` → `main.py:337` 写入 → 下次 `main.py:326` 视为未命中反复重算；前端 `useLecture.ts:258-260` → `playSegment(0)` → `useLecture.ts:144-145` `if (!seg) return;` | 状态停留在 `loading`（「正在准备讲稿…」），无错误提示，只能手动结束讲解 |
| P1-8 | 云端 slides 无运行时校验 | `routes.ts:281` `JSON.parse(String(row.slides_json)) as Slide[]` | 脏数据直接进入 `allowedTargets`，可能在 `.length` 等处抛错 → 500 |

### P2（一致性、可维护性、后续发布风险）

| 编号 | 风险 | 代码证据 | 后果 |
|---|---|---|---|
| P2-1 | 已发布产物与当前源码不一致 | `out/` mtime `2026-12-09 20:29`；`lib/api.ts` `2026-12-10 22:34`、`lib/useLecture.ts` `2026-12-10 20:01`、`components/SlideView.tsx` `2026-12-10 20:06`、`app/preview/page.tsx` `2026-12-10 23:19`；bundle 无 `/api/jobs`、无 `task_id` | 线上行为与仓库源码推断可能不同；按当前源码重新发布前需评估兼容性 |
| P2-2 | 云端缺 `/api/jobs`、`/api/perf`、QC 端点 | `routes.ts:114-338` 路由清单 | 若按当前源码发布，`GeneratingOverlay.tsx:70-93` 的轮询/取消会 404；线上永远没有质检数据 |
| P2-3 | 讲稿缓存无版本字段、无失效接口 | `db.py:59` 表结构；`routes.ts:307-309` 写入字段；前端 `useLecture.ts:344-346` 只重放缓存；`preview/page.tsx:167-192` 重新生成会换新 deck id | 规则修复后历史讲稿仍是旧 target 集合，需一次性失效策略（需用户批准） |
| P2-4 | 模型/接口默认值两端不同 | `config.py:13-14` vs `functions/llm.ts:31-32` | 本地验证通过的讲稿质量不代表线上；线上取值需查 Secrets |
| P2-5 | 云端无按任务推理开关 | `config.py:38-45`（`LLM_THINKING_<PURPOSE>`）vs `llm.ts:45-48`（仅全局） | 讲稿无法单独关推理，耗时与成本不可分任务调优 |
| P2-6 | 云端空数组缓存语义与本地相反 | `routes.ts:292-294`（命中即返回）vs `main.py:326`（空数组视为未命中） | 两端对同一份数据的重算行为不同 |
| P2-7 | 前端无讲稿版本/失效提示 | `useLecture.ts` 无版本字段；`LecturePanel.tsx` 无「重新生成讲稿」入口 | 用户无法主动刷新讲稿 |

---

## 11. 需要进一步确认的事项（含验证方案，本轮未执行）

| # | 待确认事项 | 为什么仓库无法确认 | 建议验证方案（**只读，不写入，不触发讲稿生成**） |
|---|---|---|---|
| 1 | 线上 Edge Function 实际版本是否等于仓库 `frontend/functions/` | 站点描述无函数指纹；`functions/` 在发布后被修改；仓库非 Git | 用 Qoder Sites 只读接口查询站点与发布记录（`get_site` / `get_publish_status` / `list_sites`），比对 `releaseId` / `deploymentId` 与函数部署版本；**不调用 `/api/generate` 与 `/api/decks/{id}/lecture`** |
| 2 | 线上 Secrets 是否已配置 `LLM_API_KEY` 等变量 | 仓库内无 Secrets 配置；`README.md:121` 仅说明用途 | 只读查询站点 Secrets 的**变量名与是否已设置**（不读取取值）；或由用户在平台界面确认 |
| 3 | 线上 `lectures` / `decks` 表结构与既有缓存量 | 云数据库不在仓库内 | 只读查询表结构与行数；抽样统计 `segments_json` 中 target 分布，与 SlideView 渲染条件比对 |
| 4 | 线上前端是否仍为 `2026-12-09` 发布版本 | 站点描述记录的是最后一次发布 | 只读抓取线上首页 HTML，计算 sha256 与 `indexSha256=385fb8e4…` 比对（首页加载不触发讲稿生成） |
| 5 | 线上是否存在历史讲稿缓存使用旧 target 集合 | 同 3 | 同 3；如需修复后失效，先提交方案待批准 |
| 6 | 站点是否配置了自定义域名或其他后端代理 | 仓库无部署配置文件 | 查平台站点设置 |
| 7 | 线上是否曾出现「有声音无高亮」的用户反馈 | 无日志 | 需线上日志或用户反馈记录 |

**本轮未执行任何线上验证**（含上述方案），也未调用任何 MCP 平台接口。

### 附：已发布 bundle 与当前源码的 ref 一致性校验（静态比对，已完成）

方法：解析 `frontend/out/_next/static/chunks/727-72bd83771d1aae57.js` 中 32 处 `data-lecture-ref` 上下文，与 `frontend/components/SlideView.tsx` 逐条比对。

- 32 处 = 30 处渲染属性 + 2 处选择器字符串（`querySelectorAll("[data-lecture-ref], [data-slide-anim]")` 与 `querySelector('[data-lecture-ref="…"]')`），与源码结构吻合。
- 逐条一致：封面 `title` 无条件 + `tagline/subtitle` 三元（`:171-185`）；intro `slice(0,3)`；objectives `slice(0,4)`；concept explanation + example + `slice(0,4)`；code `items.slice(0,6)` 且前缀 `steps.length ? "step-" : "point-"`；result code/output + explanation + `slice(0,4)` 且无 note；case `scenario ? … : (example && !code ? … : null)` + `slice(0,4)` + note；compare `rows.slice(0,5)` + note；flow `if(!flow.length) break` + explanation + `slice(0,5)` + note；mistakes/answer `slice(0,4)` + note；summary `slice(0,6)` 且无 note；exercise `slice(0,4)` + note；默认回退 `points.slice(0,5)` + note。
- 高亮逻辑一致：`if(!highlight||!inner||scale<=0){setBox(null);return}` → `querySelector` → `if(!el){setBox(null);return}`。
- 结论：**已发布前端的 DOM ref 集合与当前源码一致**，因此第 8 节「DOM 真值」列对线上同样成立。

---

## 12. 批次 0.2 修复建议（仅建议，本轮未实施）

> 以下均为建议，未修改任何代码；实施前需用户确认范围与顺序。

1. **统一 target 真值来源（最高优先级）**
   - 方案 A（低风险）：把云端 `allowedTargets`（`functions/lecture.ts:43-88`）按 `SlideView.tsx` 逐版式重写，与 `backend/app/lecture.py:55-186` 保持逐条对应，并加注释指向 DOM 行号。
   - 方案 B（更稳）：前端在请求讲稿时上报本页**实际渲染出的 ref 列表**（可在 `SlideView` 内收集 `data-lecture-ref`），云端/本地只在该集合内校验，彻底消除两端漂移。
2. **无效 target 一律丢弃 + 结构化日志**，不要静默改写（对照 `lecture.ts:220` 与 `lecture.py:263-271`）。
3. **空 refs 不调用 LLM**，直接返回空讲稿并记录（对照 `lecture.py:234-238`）。
4. **非对象 segment 丢弃而非抛错**（`lecture.ts:213-215`）。
5. **缓存写入改为单语句/原子操作**（`routes.ts:305-310`）。
6. **讲稿缓存加版本字段**（如 `lecture_version` / `rule_version`），规则变更时按版本失效；**历史缓存失效属于数据变更，需用户批准后再执行**。
7. **补「重新生成本页讲稿」能力**（服务端删除该页缓存 + 前端清 `scriptCache`），否则用户无法刷新讲稿。
8. **前后端能力对齐**：云端补 `/api/jobs`、`/api/perf`、QC 端点，或前端按能力降级（当前源码的 `GeneratingOverlay` 轮询/取消在云端会 404）。
9. **发布前回归**：复用批次 0.1 的 SSR 校验（`backend/tests/ssr/render_slideview.cjs`）与 4000 课件差分脚本，对「云端 allowedTargets vs DOM 真值」做全量比对；并对线上既有课件做只读抽样比对。
10. **演示前预案**：若 0.2 修复来不及发布，建议现场演示改用本地 FastAPI 链路（`NEXT_PUBLIC_API_URL` 指向本地后端），或提前清理/重建演示用课件的讲稿缓存（需批准）。

---

## 13. 本次没有修改任何业务代码的证明

1. **文件修改时间证据**（`2026-12-13 20:56` 实测）：
   - 全仓库（排除 `node_modules/`、`.next/`、`out/`、`.pytest_cache/`、`backend/data/`、`__pycache__/`）中，**没有任何文件在 `2026-12-12 00:00` 之后被修改**（`find -newermt` 结果为空）。
   - 业务源码最新 mtime：`backend/app/main.py` `2026-12-11 12:59`、`backend/app/qc_rules.py` `2026-12-11 12:57`、`backend/app/qc_models.py` `2026-12-11 12:57`、`backend/app/lecture.py` `2026-12-11 12:54`（均为批次 0.1 遗留），前端最新为 `frontend/app/preview/page.tsx` `2026-12-10 23:19`、`frontend/functions/routes.ts` `2026-12-10 23:05`。
   - 本轮唯一新增文件为本报告 `docs/THIRD_STAGE_BATCH02_LECTURE_PIPELINE_AUDIT.md`。
2. **未执行的操作**（逐项核对）：
   - 未修改任何 `.py` / `.ts` / `.tsx` 文件；
   - 未打开、未写入本地 SQLite（`backend/data/zhike.db` 本轮未被访问，`zhike.db-wal` 仍为 0 字节）；
   - 未修改历史课件、历史讲稿缓存、`.env`、Secrets；
   - 未发布 Edge Functions、未部署站点；
   - 未调用真实 LLM、未触发线上或本地讲稿生成；
   - 未清理或重建任何数据；
   - 未调用任何线上 API 或平台 MCP 接口（验证方案仅在第 11 节提出）。
3. **本轮执行过的命令类型**：文件读取、目录列举、文本检索、sha256 计算、只读 Python 解析（站点描述 JSON、bundle 文本、环境变量**变量名**）。其中对 `backend/.env` 仅输出变量名与「是否已填值」，未输出任何取值。
