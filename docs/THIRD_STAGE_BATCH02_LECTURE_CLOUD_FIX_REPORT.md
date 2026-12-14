# 智课 PPT · 第三阶段第二批 · 批次 0.2
# 云端 AI 老师讲稿 Target 规则一致性修复报告

- 报告文件：`docs/THIRD_STAGE_BATCH02_LECTURE_CLOUD_FIX_REPORT.md`
- 完成日期：2026-12-13
- 依据审查报告：`docs/THIRD_STAGE_BATCH02_LECTURE_PIPELINE_AUDIT.md`
- 结论：**代码修复通过，生产发布有条件通过**（缓存版本兼容尚未解决）
- 本批次**未发布任何线上代码**，未调用真实 LLM，未调用线上讲稿生成接口，未修改线上 Secrets。

---

## 执行环境与限制（前置说明）

| 项目 | 实际情况 |
| --- | --- |
| 本机 Deno | **未安装**，无法直接运行 Edge Function 的 Deno 测试 |
| 替代方案 | Node `v26.2.0` + `sucrase 3.35.1` 把 `frontend/functions/*.ts` 转译为 CommonJS 后执行；规则真值来自真实 `frontend/components/SlideView.tsx` 的 SSR（复用 `backend/tests/ssr/render_slideview.cjs`，React + `renderToStaticMarkup`） |
| 类型检查 | `npx tsc`（TypeScript `5.7.3`），仅检查 `functions/*.ts`（不含 `index.ts`）与 `functions/tests/*.ts` |
| Python | `C:\Users\Admin\AppData\Local\Programs\Python\Python312\python.exe -X utf8`（PATH 中的 `python` 是 WindowsApps 占位符，会静默 exit 49） |
| 未验证项 | Edge Function 在 Qoder Sites 的 **Deno 运行时**下的真实行为（`index.ts` 使用 `Deno.serve` 与平台注入的 `./_qoder/backend.mjs`）本批次无法在本机执行 |

所有测试在运行期间会主动删除 `LLM_API_KEY`、`LLM_BASE_URL`、`LLM_MODEL`、`TTS_MODEL` 环境变量（见 `frontend/functions/tests/run_node.cjs`），路由测试还会把 `globalThis.fetch` 替换为立即抛错，确保不可能误调用真实模型或外部接口。

---

## 1. 修复前问题

修复前云端 `frontend/functions/lecture.ts` 的 target 规则与真实 DOM 存在系统性偏差，且对模型异常输出做了静默改写。修复前基线数据（同一套测试、同一份 870 例 fixture，修复前 `lecture.ts` sha256 `c871dbb76cd4393a1a5a424c35a575eb3dc3c0b03118748854fc46c5ae52b512`）：

执行命令（修复前运行，输出 `%TEMP%\b02\baseline.json`）：

```bash
node frontend/functions/tests/run_node.cjs --fixture "$TEMP/lecture_fixture.json" --json "$TEMP/b02/baseline.json"
```

| 指标 | 修复前 | 验收目标 |
| --- | --- | --- |
| 测试结果 | 16 通过 / **24 失败**（共 40） | 全部通过 |
| 多报 target（云端有、DOM 无） | **917** 个（870 例中 448 例受影响） | 0 |
| 少报 target（DOM 有、云端无） | **339** 个 | 0 |
| DOM 中不存在的 target | **917** 个 | 0 |
| 顺序不一致用例 | **546** 例 | 0 |
| 与 Python 集合不一致 | **503** 例 | 0 |
| 与 Python 顺序不一致 | **546** 例 | 0 |
| 52 例人工契约 | **23 例失败** | 0 失败 |
| 空 refs 时 LLM 调用次数 | **1 次** | 0 |
| 自动补漏产生的非法 target | **3 个** | 0 |
| 输出中不在 DOM 的 target（mock 场景） | **14 个** | 0 |
| 结构化告警条数 | **0 条** | 有丢弃时必须告警 |

分组明细（修复前）：

| 分组 | 用例数 | 多报 ref（用例） | 少报 ref（用例） | 顺序不一致 | 与 Python 集合不一致 | 与 Python 顺序不一致 |
| --- | --- | --- | --- | --- | --- | --- |
| matrix | 281 | 177（83） | 100（34） | 116 | 116 | 116 |
| contract | 52 | 15（12） | 29（11） | 23 | 23 | 23 |
| history | 137 | 37（32） | 0（0） | 69 | 32 | 69 |
| random | 400 | 688（321） | 210（60） | 338 | 332 | 338 |
| **合计** | **870** | **917（448）** | **339（105）** | **546** | **503** | **546** |

典型失败信息（摘自 `baseline.json`）：

- `01 正常返回`：输出 target 不在真实 DOM 中：`scenario, example, note`
- `02 非对象 segment`：`segment: expected an object`（一个异常 segment 直接让整页讲稿失败）
- `03 空 text`：缺少 `lecture_segments_dropped` 告警
- `04 非法 target`：保留段落数量｜期望 10，实际 12（非法 target 被静默改写为默认 target）
- `05 非字符串 target`：保留段落数量｜期望 10，实际 14
- `09 allowedTargets 为空`：空 refs 的 LLM 调用次数｜期望 0，实际 1
- `10 自动补漏`：补漏产生非法 target：`scenario, example, note`
- `matrix`：232 例不一致，例如 `cover::bare_no_title` 云端 `[]`、DOM `[title]`；`cover::full` 云端多报 `subtitle`
- `contract`：46 例不一致，例如 `req03_cover_both` 云端 `[title, tagline, subtitle]`、DOM `[title, tagline]`

根因：

1. `allowedTargets()` 按“字段是否存在”计算，而不是按 SlideView 的真实渲染条件计算（封面 tagline/subtitle 未二选一、code/result/summary 无条件加 `note`、compare/flow/mistakes/answer 结构化为空时未回退默认 points、points/steps 切片上限与前缀错误）。
2. `target: allowed.has(target) ? target : defaultTarget` 把非法 target 静默改写成别的元素，高亮会指向与讲稿内容无关的元素。
3. 非对象 segment 直接抛错，整页讲稿生成失败。
4. 空 refs 仍然调用 LLM 并生成默认 title 段。
5. 自动补漏基于错误的 refs 集合，补出 DOM 中不存在的“幽灵 target”。

---

## 2. 修改文件清单

| 文件 | 动作 | sha256（前 → 后） |
| --- | --- | --- |
| `frontend/functions/lecture.ts` | **修改**（重写 `allowedTargets` 与 `generateLecture` 的校验/告警/空 refs/补漏逻辑） | `c871dbb76cd4393a1a5a424c35a575eb3dc3c0b03118748854fc46c5ae52b512` → `f9a0821abf59cba5c6373553063117cbce130f749bf8c342685502086903bb35` |
| `frontend/functions/tests/harness.ts` | 新增（极简测试框架，无第三方依赖） | 新文件 |
| `frontend/functions/tests/target_rules.test.ts` | 新增（16 个 target 规则测试） | 新文件 |
| `frontend/functions/tests/generate_lecture.test.ts` | 新增（17 个 mock chatJson 测试） | 新文件 |
| `frontend/functions/tests/routes_lecture.test.ts` | 新增（7 个路由 mock 测试） | 新文件 |
| `frontend/functions/tests/run_node.cjs` | 新增（Node 运行器：SSR 复核 + 转译 + 基准 + JSON 输出） | 新文件 |
| `backend/scripts/export_lecture_target_cases.py` | 新增（**只读** fixture 导出器，测试辅助文件） | 新文件 |
| `docs/THIRD_STAGE_BATCH02_LECTURE_CLOUD_FIX_REPORT.md` | 新增（本报告） | 新文件 |

**未修改（已用 sha256 / mtime 核对）**：

| 文件 | sha256 | mtime |
| --- | --- | --- |
| `frontend/functions/limits.ts` | `d07be6f7d4932aba2af6f6abe5b0fc73a052767129d4af391c7a990ca9c3d1a1`（未变） | 2026-12-10 19:53 |
| `frontend/functions/routes.ts` | `3676f69620f0cf28e22f77eeab2fa8b56a3b458c05cec0c4816d6aee79a45243` | 2026-12-10 23:05 |
| `frontend/components/SlideView.tsx` | `e5d10b4f8e438854f8c7d1c7797761416497f36367590ebdf7ab081985e91bf1`（未变） | 2026-12-10 20:06 |
| `backend/app/lecture.py` | `95a9fe8f75c7dab1f6c118b664f23f373f2bbb479befc294520e5289be78d6bd`（未变） | 2026-12-11 12:54 |
| `backend/app/db.py` | — | 2026-12-11 12:17 |
| `backend/app/main.py` | — | 2026-12-11 12:59 |
| `backend/tests/ssr/render_slideview.cjs` | — | 2026-12-11 13:03 |

说明：`backend/scripts/export_lecture_target_cases.py` 位于 `frontend/functions/` 之外，属于任务允许的“必要的测试辅助文件”。它只做三件事：组装用例、对真实 SlideView 做 SSR 取 `data-lecture-ref`、附带 Python `allowed_targets` 结果；历史数据先把 `data/zhike.db` 复制到临时目录再以 `file:{copy}?mode=ro` 打开副本，**不连接生产库、不调用 `init_db`、不写任何表、不调用 LLM**。

---

## 3. 每个文件的具体修改

### 3.1 `frontend/functions/lecture.ts`

保留未改：`LECTURE_SYSTEM` 提示词（937 字符，sha256 `7d5799dd1ec9dac91079b9689af5ba941da5ddb69dd8fb435bcdc4952ebc6b74`）、`fallbackSegment()`、`slideDumpJson()`。删除 `limits.ts` 导入与 `pyStr` 辅助函数（讲稿 target 规则与生成上限无关，见 3.1.1）。

新增常量与辅助函数：

```ts
const MAX_SEGMENTS = 16;
const MAX_TEXT_LENGTH = 200;
const MAX_LOGGED_TARGETS = 16;
const MAX_LOGGED_TARGET_LENGTH = 64;

function warn(event: string, fields: Record<string, unknown>): void {
  // 结构化告警：只记录版式、丢弃数量与 target，不记录课件正文与任何凭证。
  console.warn(JSON.stringify({ event, ...fields }));
}
function isRecord(value: unknown): value is Record<string, unknown> { /* 排除 null 与数组 */ }
function describeNonString(value: unknown): string { /* "<non-string: null|array|number|object|boolean>" */ }
function truncate(value: string): string { /* 超过 64 字符截断并加 … */ }
function pushIndexed(refs: string[], prefix: string, items: readonly unknown[], cap: number): void { /* min(len, cap) */ }
function fallbackBodyRefs(slide: Slide): string[] { /* point-0..4 + note */ }
```

**3.1.1 `allowedTargets(slide)`（重写，新增 `export`）**

按 SlideView 真实渲染条件逐版式计算，封面与非封面分开：

- 封面：`title` 无条件存在（内容回退到 deckTitle）；`tagline` 与 `subtitle` 严格二选一（`tagline` 优先）。
- 非封面：`title` 仅在 `slide.title` 非空时存在。
- 逐版式条件元素、切片上限与前缀见第 5 节对照表。
- `compare / flow / mistakes / answer` 在结构化数据为空时 `break` 出 `switch`，落到 `fallbackBodyRefs()`（默认 `point-0..4` + `note`），与 SlideView 的 `break` 回退一致；`bullets` 与未知版式同样走默认渲染。

**3.1.2 `generateLecture()`**

| 行为 | 修复前 | 修复后 |
| --- | --- | --- |
| 空 refs | 仍调用 LLM，生成默认 title 段 | 不调用 LLM、**不生成默认 title 段、不补漏**，`warn("lecture_empty_targets", { layout })` 后返回 `[]` |
| 原始响应非对象 | `raw.segments` 抛错 | `isRecord(raw) ? raw["segments"] : undefined`；`segments` 存在但非数组时 `warn("lecture_segments_invalid", { layout, received })` |
| 非对象 segment | 抛 `segment: expected an object`，整页失败 | 计入 `droppedNonObject` 并丢弃，其余段落继续 |
| text 非字符串 | `String(...)` 强制转换 | 丢弃（`undefined` 计入 `droppedEmptyText`，其他计入 `droppedNonStringText`） |
| text 为空/纯空白 | 丢弃（无告警） | 丢弃并计入 `droppedEmptyText` |
| target 非字符串 | 强制转换后校验 | 丢弃并计入 `droppedNonStringTarget`，日志只记录类型描述（如 `<non-string: object>`），**不打印原始值** |
| target 不在 allowed | **静默改写为 `refs[0]`** | **丢弃**，计入 `droppedInvalidTarget`，日志记录截断后的 target（≤64 字符，最多 16 个） |
| 告警 | 无 | 一条 `lecture_segments_dropped`，含 `layout`、`dropped`、`invalidTargets` 与 5 个分类计数 |
| 全部 segment 无效 | — | 退回 `fallbackSegment(refs[0])`，`refs[0]` 必在 DOM 中 |
| 补漏 | 基于错误 refs，可能补出幽灵 target | `missing = refs.filter(ref => !covered.has(ref) && ref !== "title")`；`clean.length > 1` 时插在最后一段之前，否则追加；`title` 不补漏 |
| 长度/段数限制 | 200 字 / 16 段 | 保持不变（`text.slice(0, 200)`、`segments.slice(0, 16)`、`clean.slice(0, 16)`） |
| 提示词 target 列表 | — | `该页可用 target：[${refs.map(JSON.stringify).join(", ")}]`，与 `allowedTargets` 完全一致（测试断言） |

日志安全：告警只含 `layout`、计数与 target 字符串，不含 `explanation` / `note` 全文、不含任何凭证（测试断言：告警中不得出现完整 `explanation`、完整 `note`、`Bearer`、对象 target 的原始内容）。

### 3.2 `frontend/functions/tests/harness.ts`（新增）

极简框架，不引入任何测试依赖：`FixtureCase` / `Fixture` / `RunnerInfo` 类型、`setFixture` / `fixture` / `casesOf` / `caseByName`、`suite` / `test`、`assert` / `assertEqual` / `assertArrayEqual` / `assertSameSet`、`metrics` / `record`、`captureWarnings()`（接管 `console.warn`）、`parseWarning()`、`runAll()`。

### 3.3 `frontend/functions/tests/target_rules.test.ts`（新增，16 个测试）

对 matrix / contract / history / random 四组分别统计 `overRefs`、`overCases`、`underRefs`、`underCases`、`duplicateRefs`、`nonExistentRefs`、`orderMismatch`、`domDuplicateRefs`、`pythonSkipped`、`pythonSetMismatch`、`pythonOrderMismatch`，并覆盖：fixture 与当前 SlideView 的 sha256 一致且 DOM 已用真实 SSR 复核、52 例人工 `expected`、870 例 Python 集合一致、870 例 Python 顺序一致、`allowedTargets` 纯函数（不修改传入 slide）、14 版式覆盖、6 组关键边界（封面 title 恒存在与 tagline/subtitle 二选一、正文空标题不给 title 且空页面返回空数组、code 前缀切换与上限 6 且无 note、summary/result 无 note 且 case 的 scenario/example 二选一、结构化为空回退默认 points+note）、汇总统计。

### 3.4 `frontend/functions/tests/generate_lecture.test.ts`（新增，17 个测试）

14 个规定场景 + 提示词 target 一致性 + 告警不泄露 + 汇总。所有场景使用 mock `chatJson`，不读 Secrets、不请求外部接口。详见第 9 节。

### 3.5 `frontend/functions/tests/routes_lecture.test.ts`（新增，7 个测试）

内存版 fake `DbClient`（`select/eq/order/limit/insert/update/delete` + thenable）与 fake `StorageLike`，并用 `withNoNetwork()` 把 `globalThis.fetch` 换成立即抛错。覆盖：缓存命中不调用 LLM 且不写库、页码非法 400、页码越界 404、课件 ID 非法 404、缓存未命中且 AI 未配置返回 503 `ai_not_configured`（不发起网络请求、不写库、不泄露堆栈）、数据服务异常返回 503 `storage_error`（不泄露 `postgres://` 等内部连接信息）、未知路径 404。

### 3.6 `frontend/functions/tests/run_node.cjs`（新增）

- 启动时删除 `LLM_API_KEY` / `LLM_BASE_URL` / `LLM_MODEL` / `TTS_MODEL`。
- 未指定 `--fixture` 时调用 `backend/scripts/export_lecture_target_cases.py` 只读导出。
- `--no-verify-dom` 之外默认**重新执行** `backend/tests/ssr/render_slideview.cjs`，把 fixture 的 `dom` 与新鲜 SSR 结果逐例比对（`domVerify`）。
- 用 sucrase 转译 `functions/*.ts`（不含 `index.ts`）与 `tests/*.ts`，`rewriteRequires` 把 `./x.ts` 改写为 `./x.cjs`。
- `--bench`（单版本）、`--bench-baseline <file>`（**同一进程内交替计时**的 A/B 对比，并输出 `changedCases`）、`--bench-iterations`、`--filter`、`--json`。
- 退出码 0/1。

### 3.7 `backend/scripts/export_lecture_target_cases.py`（新增，只读）

组装 870 例（matrix 281 / contract 52 / history 137 / random 400，random 种子 `20261213`），对真实 SlideView 做 SSR 取 `data-lecture-ref`（去重后保留文档顺序），并附带 Python `allowed_targets(Slide.model_validate(slide))` 结果。历史数据读取方式：复制 `data/zhike.db`（及非空 `-wal`/`-shm`）到临时目录后以只读 URI 打开副本，**生产库不建立任何连接**。

---

## 4. target 规则对齐情况

执行命令（修复后，最终一次运行）：

```bash
node frontend/functions/tests/run_node.cjs --fixture "$TEMP/lecture_fixture.json" --json "$TEMP/b02/report_final.json"
```

| 指标 | 修复前 | 修复后 | 验收目标 | 结论 |
| --- | --- | --- | --- | --- |
| 用例总数 | 870 | 870 | — | — |
| 多报 target | 917 | **0** | 0 | 达标 |
| 少报 target | 339 | **0** | 0 | 达标 |
| 重复 target | 0 | **0** | 0 | 达标 |
| DOM 中不存在的 target | 917 | **0** | 0 | 达标 |
| 顺序不一致用例 | 546 | **0** | 0 | 达标 |
| DOM 自身重复 ref | 0 | **0** | 0 | 达标 |
| 与 Python 集合不一致 | 503 | **0** | 0 | 达标 |
| 与 Python 顺序不一致 | 546 | **0** | 0 | 达标 |
| 覆盖版式 | 14 | **14（missing: []）** | 14 | 达标 |
| 纯函数（不修改 slide） | 0 例被改 | **870 例 0 例被改** | 0 | 达标 |
| 真实 SSR 复核 | 870 例 0 不一致 | **870 例 0 不一致** | 0 | 达标 |

补充事实：

- fixture 记录 `meta.slideview_sha256 = e5d10b4f8e438854f8c7d1c7797761416497f36367590ebdf7ab081985e91bf1`，与当前 `frontend/components/SlideView.tsx` 完全一致；运行器每次都会重新跑 SSR 复核，不一致即判失败。
- 870 例中单页最多 **10** 个 ref（`random::0322`），远低于 `MAX_SEGMENTS = 16`，因此 16 段上限不会造成“合法 ref 被截断”的漏讲。
- 870 例中 **14 例** DOM 为空（matrix 13 例 `*::bare_no_title` + random 1 例），全部为“标题为空且无任何可讲解元素”的页面；**历史 137 页中 0 例**为空，说明现网课件不存在空 refs 页面。

---

## 5. 云端与 Python 规则对照表

`frontend/functions/lecture.ts::allowedTargets` 与 `backend/app/lecture.py::allowed_targets` 逐版式对照（两者均以 SlideView 真实渲染为唯一真值）：

| 版式 | SlideView 真实渲染条件 | 云端 TypeScript | Python | 一致 |
| --- | --- | --- | --- | --- |
| cover | `title` 恒渲染（内容回退 deckTitle）；`tagline` 优先，否则 `subtitle`，**只渲染一个** | `["title"]` + `tagline` XOR `subtitle` | 同左 | ✅ |
| intro | `scenario`（非空）；`point-0..2`（上限 3）；`note`（非空） | 同左 | 同左 | ✅ |
| objectives | `point-0..3`（上限 4）；`note`（非空） | 同左 | 同左 | ✅ |
| concept | `explanation`、`example`（各自非空）；`point-0..3`（上限 4）；`note`（非空） | 同左 | 同左 | ✅ |
| code | `explanation`（非空）；`items = steps.length ? steps : points`，前缀随之切换为 `step-` / `point-`，**上限 6**；`code` 存在时加 `code`，`code.output` 非空时加 `output`；**无 note** | 同左 | 同左 | ✅ |
| result | `code` / `output`（同上）；`explanation`（非空）；`point-0..3`（上限 4）；**无 note** | 同左 | 同左 | ✅ |
| case | `scenario` 存在时**不渲染** `example`；`example` 还要求本页**无 code**；`code` / `output`（同上）；`point-0..3`（上限 4）；`note`（非空） | 同左 | 同左 | ✅ |
| compare | `rows` 非空：`row-0..4`（上限 5）+ `note`；`rows` 为空：`break` → 默认 `point-0..4` + `note` | 同左 | 同左 | ✅ |
| flow | `flow` 非空：`explanation`（非空）+ `step-0..4`（上限 5）+ `note`；为空：默认回退 | 同左 | 同左 | ✅ |
| mistakes | 非空：`row-0..3`（上限 4）+ `note`；为空：默认回退 | 同左 | 同左 | ✅ |
| answer | 非空：`row-0..3`（上限 4）+ `note`；为空：默认回退 | 同左 | 同左 | ✅ |
| summary | `point-0..5`（上限 6）；**无 note** | 同左 | 同左 | ✅ |
| exercise | `point-0..3`（上限 4）；`note`（非空） | 同左 | 同左 | ✅ |
| bullets / 未知版式 | SlideBody 默认要点渲染：`point-0..4`（上限 5）+ `note`（非空） | 同左 | 同左 | ✅ |
| 非封面 title | 仅 `slide.title` 非空时渲染 | `slide.title ? ["title"] : []` | 同左 | ✅ |

**规则层面**：870 例逐例比对，云端与 Python 的 target **集合**与**顺序**全部一致（`pythonParity: compared 870, setMismatch 0, orderMismatch 0`；`pythonOrder: compared 870, orderMismatch 0`）。

**生成层面（`generateLecture` vs `generate_lecture`）的原则一致，但有 4 处刻意的实现差异，如实记录**：

| 差异点 | 云端 TypeScript | 本地 Python | 说明 |
| --- | --- | --- | --- |
| text 非字符串 | 丢弃（计入 `droppedNonStringText` / `droppedEmptyText`） | `str(seg.get("text", "")).strip()` 强制转换 | 云端更严格，避免把 `{"text": 42}` 变成讲稿 |
| 原始响应非对象 | `isRecord` 保护，返回空并告警 | `raw.get("segments")` 会抛 `AttributeError` | 云端更健壮，不因响应异常让整页失败 |
| 空 text 丢弃计数 | 计入告警的 `droppedEmptyText` | 静默 `continue`，不计入 `rejected` | 云端告警信息更完整 |
| 告警字段 | 结构化 JSON：`layout` + 计数 + 截断后的 target（**不含页面标题与正文**） | `logger.warning` 含页面标题与 `rejected` 原始值（`default=str`） | 云端按任务要求不输出完整课件内容与隐私信息 |

补漏逻辑两者完全一致：`missing = refs 中未被覆盖且 != "title"`；`len(clean) > 1` 时插在最后一段之前，否则追加；最终 `[:16]`。

---

## 6. 281 例 SSR 测试结果

| 项目 | 结果 |
| --- | --- |
| 执行命令 | `node frontend/functions/tests/run_node.cjs --fixture "$TEMP/lecture_fixture.json" --json "$TEMP/b02/report_final.json"` |
| 用例数 | 281（`rules.matrix.cases = 281`） |
| DOM 真值来源 | 真实 `SlideView.tsx` 的 SSR（`renderToStaticMarkup`），提取 `data-lecture-ref` 去重后按文档顺序 |
| DOM 复核 | `domVerify: { cases: 870, mismatches: 0 }`（运行器每次重新 SSR 比对） |
| 多报 / 少报 | **0 / 0** |
| 重复 / 不存在 target | **0 / 0** |
| 顺序不一致 | **0** |
| 与 Python 集合 / 顺序不一致 | **0 / 0** |
| 测试结论 | `matrix：与真实 DOM 0 多报、0 少报、0 重复、顺序一致` **通过** |

修复前同一组为：多报 177（83 例）、少报 100（34 例）、顺序不一致 116、与 Python 集合不一致 116。

---

## 7. 52 例契约测试结果

| 项目 | 结果 |
| --- | --- |
| 用例数 | 52（`rules.contract.cases = 52`） |
| 人工写死的 `expected` 比对 | `rules.contractExpected: { cases: 52, failed: 0 }` → **52/52 全部通过** |
| 与真实 DOM 比对 | 多报 0、少报 0、重复 0、不存在 0、顺序不一致 0 |
| 与 Python 比对 | 集合不一致 0、顺序不一致 0 |
| 测试结论 | `52 例人工契约：云端结果与人工写死的 expected 完全一致` **通过** |

修复前：23/52 失败，典型如 `req03_cover_both` 云端 `[title, tagline, subtitle]`、DOM `[title, tagline]`（多报 `subtitle`）。

---

## 8. 历史 137 页测试结果

| 项目 | 结果 |
| --- | --- |
| 数据来源 | `backend/data/zhike.db` 中 9 份课件的 `slides_json` 原文，共 137 页（`rules.history.cases = 137`） |
| 读取方式 | 复制数据库到临时目录后以 `file:{copy}?mode=ro` 只读打开副本；**未对生产库建立连接、未写入、未重新生成任何讲稿** |
| 多报 / 少报 | **0 / 0** |
| 重复 / 不存在 target | **0 / 0** |
| 顺序不一致 | **0** |
| 与 Python 集合 / 顺序不一致 | **0 / 0** |
| 空 DOM 页 | **0**（历史课件不存在空 refs 页面） |
| 测试结论 | `history：与真实 DOM 0 多报、0 少报、0 重复、顺序一致` **通过** |

修复前：多报 37（32 例）、顺序不一致 69、与 Python 集合不一致 32。

事件前后一致性佐证：21:04 导出的 fixture 与 21:16 导出的 fixture **sha256 完全相同**（`af3f8f6dadf038b9c6358971590a5e676007bb16cc70f9427fa37da95d3d8f91`，870 例，history 分组逐例相同），说明历史课件数据在本批次期间未被改动（详见附录 B）。

---

## 9. Mock LLM 测试结果

执行命令同上（`run_node.cjs`，运行期间 `LLM_API_KEY` 等环境变量被删除，`chatJson` 全部为 mock）。

| # | 场景 | 断言要点 | 结果 |
| --- | --- | --- | --- |
| 01 | 正常返回 | 合法 segment 原样保留、顺序不变、0 告警、chatJson 调用 1 次 | 通过 |
| 02 | 非对象 segment | `null`/字符串/数字/数组安全丢弃，其余段落保留，告警含 `layout` 与 `droppedNonObject=4` | 通过 |
| 03 | 空 text | `""`、纯空白、缺 `text` 全部丢弃，`droppedEmptyText=3` | 通过 |
| 04 | 非法 target | 丢弃且**不改写**，`invalidTargets` 含 `point-99`、`subtitle` | 通过 |
| 05 | 非字符串 target | 数字/null/对象/布尔全部丢弃，告警只记录 `<non-string: …>` 类型描述，**不打印对象原始内容** | 通过 |
| 06 | 超长 text | 500 字截断为 200 字，内容为原文前 200 字 | 通过 |
| 07 | 超段数 segments | 20 段输入 → 输出 16 段，首尾段正确 | 通过 |
| 08 | 全部 segment 无效 | 退回 `refs[0]` 兜底段并补齐其余 ref，所有 target 必在 DOM | 通过 |
| 09 | allowedTargets 为空 | **不调用 LLM**、不生成 title 段、不补漏、返回 `[]`、有 `lecture_empty_targets` 告警 | 通过 |
| 10 | 自动补漏 | 只补真实存在的 target、插在结尾小结之前、`title` 不补漏、小结仍在最后 | 通过 |
| 11 | 缺少可选字段 | 只有 `layout` + `title` 时规则与生成均正常 | 通过 |
| 12 | 异常 JSON | `{}`、`segments: null`、`segments: "不是数组"`、对象型 segments、整体 `null` 均不抛异常 | 通过 |
| 13 | LLM 超时 | `LLMError("llm_timeout")` **原样抛出**（同一实例），不产生讲稿告警 | 通过 |
| 14 | LLM 错误 | `LLMError` 与普通 `Error` 均原样抛出，不包装成不透明错误 | 通过 |
| — | 提示词一致性 | 提示词中的 `该页可用 target：[...]` 与 `allowedTargets` 完全一致 | 通过 |
| — | 告警不泄露 | 告警不含完整 `explanation`、完整 `note`、`Bearer` | 通过 |
| — | 汇总 | `emptyRefsLlmCalls === 0`、`fillIllegalTargets === 0`、`outputTargetsNotInDom === 0` | 通过 |

mock 场景统计（`metrics.mock`，修复后）：

| 指标 | 修复前 | 修复后 |
| --- | --- | --- |
| 场景计数 | 16 | 16 |
| 空 refs 触发 LLM 调用 | **1** | **0** |
| 补漏生成段落数 | 8 | 5 |
| 补漏产生的非法 target | **3** | **0** |
| 输出中不在 DOM 的 target | **14** | **0** |
| 丢弃段落总数 | 0 | 17 |
| 其中：非对象 / 空 text / 非字符串 text / 非字符串 target / 非法 target | 0/0/0/0/0 | 5 / 4 / 0 / 4 / 4 |
| 告警条数（含 layout 的条数） | 0（0） | 10（10） |

---

## 10. 无效 target 处理结果

| 要求 | 实现 | 证据 |
| --- | --- | --- |
| segment 必须是对象 | `isRecord(seg)`，否则 `droppedNonObject++` 并 `continue` | 场景 02、08；`droppedNonObject = 5` |
| text 必须是有效非空文本 | 非字符串丢弃；`trim()` 后为空丢弃 | 场景 03；`droppedEmptyText = 4` |
| target 必须是合法字符串 | 非字符串丢弃，日志只记类型 | 场景 05；`droppedNonStringTarget = 4` |
| target 不在 allowedTargets 时丢弃 | `if (!allowed.has(target)) { droppedInvalidTarget++; continue; }` | 场景 04；`droppedInvalidTarget = 4` |
| 记录结构化 warning（layout / invalid target / 丢弃数量） | `console.warn(JSON.stringify({ event: "lecture_segments_dropped", layout, dropped, invalidTargets, droppedNonObject, droppedEmptyText, droppedNonStringText, droppedNonStringTarget, droppedInvalidTarget }))` | `warningsWithLayout = 10 / warningsTotal = 10` |
| **不得把无效 target 改写为其他 target** | 代码中已不存在任何回退赋值；测试断言“保留段落 target 未被改写” | 场景 04 通过；`lecture.ts` 中无 `defaultTarget` 改写逻辑 |
| 日志不得输出 API Key / 隐私 / 完整课件内容 | 告警仅含 `layout`、计数与截断后的 target | `告警不泄露完整课件内容` 测试通过 |
| 非对象 segment 不得让整页失败 | 逐段 `continue` | 修复前该场景抛 `segment: expected an object`，现通过 |
| 保留长度与段数限制 | 200 字 / 16 段 | 场景 06、07 通过 |

---

## 11. 空 refs 处理结果

| 要求 | 实现 | 证据 |
| --- | --- | --- |
| 不调用 LLM | `if (!refs.length) { warn(...); return []; }` 在构造 prompt 与调用 `chat` **之前**返回 | 场景 09：`emptyRefsLlmCalls = 0`（修复前为 1） |
| 不生成默认 title target | 直接返回 `[]`，不进入兜底逻辑 | 场景 09 断言 `!segments.some(s => s.target === "title")` |
| 不调用自动补漏 | 提前返回，补漏代码不可达 | 场景 09 |
| 不生成伪讲稿 | 返回空数组 | 场景 09 |
| 返回空 segments | `[]` | 场景 09 |
| 记录必要 warning | `lecture_empty_targets`，含 `layout` | 场景 09 断言告警存在且每条告警都含 `layout` |

空 refs 的实际分布：870 例中 14 例（matrix 13 + random 1），历史 137 页中 0 例。

**空 segments 的缓存行为（按任务要求单独评估，未扩大范围）**：`routes.ts` 会把 `[]` 以 `segments_json = "[]"` 写入 `lectures` 表并在后续请求中直接返回；前端 `frontend/lib/useLecture.ts` 在拿到空数组后会 `patch({ segments: [], segIndex: 0 })` 并调用 `playSegmentRef.current(0)`，而 `playSegment` 对不存在的 segment 直接 `return`，**状态会停留在 `loading`**（既不报错也不前进）。这属于独立问题，本批次未修改前端讲解 UI，详见第 15 节。

---

## 12. 自动补漏验证结果

| 要求 | 实现 | 证据 |
| --- | --- | --- |
| missing refs 只能来自准确的 allowedTargets | `missing = refs.filter(ref => !covered.has(ref) && ref !== "title")`，`refs` 即 `allowedTargets(slide)` | 场景 10；870 例规则测试 |
| 任何补漏 target 必须存在于真实 DOM | 规则 0 多报 ⇒ 补漏集合必为 DOM 子集 | `fillIllegalTargets = 0`（修复前 3） |
| title 是否补漏与本地一致 | 两者都排除 `title` | 场景 10 断言；Python `generate_lecture` 同为 `ref != "title"` |
| 不得补入未渲染的 target | 同上 | `outputTargetsNotInDom = 0`（修复前 14） |
| 补漏顺序与本地一致 | `clean.length > 1` 时 `splice(clean.length - 1, 0, ...extra)`，否则追加；与 Python `clean[:-1] + extra + clean[-1:]` 等价 | 场景 10 断言“结尾小结仍在最后”“段落总数 = 模型段落 + 补漏段落” |
| 不得绕过 target 校验 | 补漏段落直接由 `allowedTargets` 生成，不经过模型输出 | 场景 10、08 |

修复后补漏共生成 5 段（`fillSegments = 5`），全部 target 在 DOM 中；`title` 未被补漏。

---

## 13. 性能对比

target 规则为纯确定性计算：单次调用 O(refs 数量)，无额外 LLM 调用、无数据库请求、不重复解析 slide（`allowedTargets` 在 `generateLecture` 内只计算一次并复用于提示词、校验与补漏）。`limits.ts` 未被引入，生成上限与 DOM 规则互不影响。

**A/B 交替计时（同一进程内交替执行，避免跨进程 JIT 差异）**

执行命令（重复 4 次）：

```bash
node frontend/functions/tests/run_node.cjs --fixture "$TEMP/lecture_fixture.json" \
  --bench-baseline "$TEMP/b02/lecture.before.ts" --bench-iterations 500 --json <out.json>
```

每次 500 轮 × 870 例，`lecture.before.ts` 为修复前版本（sha256 `c871dbb7…`）：

| 运行 | 基线 ns/次 | 修复后 ns/次 | 比值 | 结果变化用例数 |
| --- | --- | --- | --- | --- |
| after_ab | 128.4 | 135.2 | 1.053 | 546 |
| ab_1 | 126.9 | 131.1 | 1.034 | 546 |
| ab_2 | 124.2 | 134.2 | 1.080 | 546 |
| ab_3 | 137.6 | 146.9 | 1.068 | 546 |

均值约 **+5.9%**（比值 1.034 ~ 1.080），单次调用绝对值在 **131 ~ 147 ns** 量级；`changedCases = 546` 与修复前“顺序不一致 546 例”完全对应，说明性能差异全部来自规则本身变复杂（逐版式条件判断），而非额外开销。

**参考量级（不同语言、不同数据模型，仅供对照）**：Python `allowed_targets`（含 pydantic 属性访问）在同一份 870 例 fixture 上 300 轮实测 **1078.7 ns/次**（mean 0.9385 ms / 870 例，median 0.9265 ms，min 0.7437 ms，max 1.5268 ms）。云端单次调用比 Python 快约 7~8 倍，主要因为云端直接在已校验的 JSON 上计算，而 Python 路径含 pydantic 模型属性访问。

**单版本基准（跨进程，波动较大，仅作记录）**：修复后 `--bench` 300 轮为 200.1 ns/次（mean 0.1741 ms / 870 例）。跨进程数据与 A/B 交替计时不可直接比较，结论以 A/B 为准。

---

## 14. 缓存兼容风险

### 14.1 现状

云端 `frontend/functions/routes.ts` 的讲稿缓存读写：

- 读：`db.from("lectures").select("segments_json").eq("deck_id", id).eq("slide_index", index).limit(1)`，命中即 `JSON.parse` 后直接返回。
- 写：先 `DELETE`（同 deck + slide_index）再 `INSERT { deck_id, slide_index, segments_json, created_at }`。
- **表结构中没有版本字段**（无 `lecture_version` / `rule_version`）；仓库内也没有该表的 `.sql` 定义文件（云端数据库 Schema 由平台侧管理，本批次未查看、未修改）。

因此：**缓存命中路径完全绕过 `allowedTargets` 与 segment 校验**，只要旧缓存行存在，返回的就是旧规则生成的讲稿。

### 14.2 旧缓存确实可能包含无效 target（实测证据）

本机生产库（`backend/data/zhike.db`，与云端同构的 `lectures` 表）现有 **18 行**讲稿缓存、**119 个** segment。把这 119 个 segment 的 target 与真实 DOM（fixture 中的 history 用例）逐个比对：

- **10 个 segment 的 target 在真实 DOM 中不存在**，分布在 **9 行**缓存中：

| 缓存行（deck::页） | 生成时间 | DOM 中不存在的 target | 该页真实 DOM |
| --- | --- | --- | --- |
| `e63355aa4b28::1` | 2026-12-09 | `title` | scenario, point-0..2, note |
| `e98ce7ec0f8a::1` | 2026-12-10 | `title` | scenario, point-0..2, note |
| `e98ce7ec0f8a::4` | 2026-12-10 | `title` | explanation, example, point-0..3, note |
| `e98ce7ec0f8a::10` | 2026-12-10 | `title` | scenario, code, output, point-0..3, note |
| `e98ce7ec0f8a::11` | 2026-12-10 | `title` | row-0..2, note |
| `e98ce7ec0f8a::12` | 2026-12-10 | `title` | point-0..2, note |
| `e98ce7ec0f8a::13` | 2026-12-10 | `title` | row-0..2, note |
| `e98ce7ec0f8a::14` | 2026-12-10 | `title`, `note` | point-0..4（summary 版式无 note） |
| `4baae3dd921b::15` | 2026-12-10 | `note` | title, point-0..5（summary 版式无 note） |

这些行均由**旧规则**生成（2026-12-09 / 12-10，早于批次 0.1）。前端 `SlideView.tsx` 对找不到的 ref 会 `setBox(null)`（静默不高亮），`frontend/lib/useLecture.ts` 直接用 `segments[segIndex].target` 作为高亮 ref，**没有任何兜底或映射**，所以这类缓存会表现为“语音在播、高亮框消失”。

> 说明：以上是**本地**库的真实数据，用于证明“旧缓存可能包含无效 target”这一风险成立；**云端** `lectures` 表本批次未连接、未读取，其内容未知，但表结构与生成规则同源，风险同样成立。

### 14.3 缓存版本方案（仅提出，未实施，未执行任何 DDL）

| 方案 | 做法 | 是否需要 DDL | 优点 | 风险 |
| --- | --- | --- | --- | --- |
| A（推荐） | 在 `segments_json` 内嵌版本：写入 `{"v":2,"segments":[...]}`，读取时兼容旧数组形态（视为 v1），按版本决定是否重新生成 | **否** | 不动表结构、可灰度、旧数据可读 | 需要修改 `routes.ts`（**超出本批次允许范围**） |
| B | 新增 `lecture_version` / `rule_version` 列，按课件或页面失效 | 是（**必须作为下一批单独任务**） | 语义清晰、可按页精准失效、可统计 | 需要平台侧 Schema 变更与迁移 |
| C | 用 `created_at` 与“规则发布时间”比较，命中旧缓存则重新生成 | 否 | 零 Schema 变更 | 需要可靠的部署时间常量；无法区分同一时刻的其他原因 |
| D | 独立“重新生成讲稿”接口（按课件/按页），由前端或运维显式触发 | 否 | 可控、可审计 | 需要新增接口与前端入口（超出本批次范围） |

同时建议评估：旧缓存是否允许继续读取、新旧缓存如何区分、失效粒度（按课件 / 按页）、是否需要独立重新生成接口。

### 14.4 其他缓存相关风险

- `routes.ts` 读取缓存时 `JSON.parse(String(cached[0].segments_json))` **无异常保护**：若历史行 JSON 损坏，会抛出非 `AppError` 异常并返回 500「服务暂时不可用」。本批次未修改 `routes.ts`，记录为待办。
- 缓存写入使用 `DELETE` + `INSERT` 两条语句，**非事务**；若 `INSERT` 失败，该页缓存会被清空且不会自动恢复。平台是否支持事务未验证（不假设支持）。
- 空 segments（`[]`）会被缓存并直接返回，前端会停在 `loading`（见第 11、15 节）。

---

## 15. 尚未解决的问题

1. **缓存版本兼容未解决**（第 14 节）：修复后的规则只对“缓存未命中”的页面生效；命中旧缓存的页面仍返回旧 target。方案 A/B/C/D 均未实施，其中 A/C/D 需要修改 `routes.ts`，超出本批次允许范围，B 需要 DDL，按任务要求必须作为下一批单独任务。
2. **线上代码仍是旧版本**：本批次未发布 Edge Functions、未发布前端站点、未修改线上 Secrets。线上 AI 老师当前仍按旧规则运行。
3. **空 segments 的前端 loading 问题**：`allowedTargets` 为空时云端返回 `[]`，前端 `useLecture.ts` 会停在 `loading`（`playSegment` 对不存在的 segment 直接 `return`）。现有 137 页历史课件中不存在空 refs 页面，因此现网暂无触发场景；属于独立问题，本批次未修改前端讲解 UI。
4. **缓存读取缺少 JSON 解析保护**、**DELETE + INSERT 非事务**（第 14.4 节）。
5. **Deno 运行时未验证**：本机无 Deno，全部测试在 Node + sucrase 下完成；`index.ts`（`Deno.serve` + 平台注入的 `./_qoder/backend.mjs`）在 Qoder Sites 上的真实运行行为未验证。
6. **前端讲解 UI 未做完整审计**：本批次只确认了「前端直接使用 `segments[segIndex].target` 作为 `[data-lecture-ref="…"]` 选择器，找不到元素时静默不高亮」这一条路径；未审计其它 UI 路径（例如 TTS 失败回退、翻页同步、进度计算）在异常 target 下的表现。
7. **与 Python 的生成层差异**（第 5 节）：非字符串 text、非对象响应、空 text 计数、告警字段 4 处刻意差异；target 规则层面完全一致。
8. **生产数据库在本批次期间被外部进程写入**（附录 B）：`backend/data/zhike.db` 于 2026-12-13 21:14:41~42 新增 2 行讲稿缓存。**不是本批次代码、测试或命令所为**，历史 16 行缓存未被删除或覆盖；是否保留这 2 行由用户决定，本批次未做任何处理。

---

## 16. 是否具备发布条件

**结论：代码修复通过，生产发布有条件通过。**

对照第 13 节验收标准：

| 验收项 | 状态 | 依据 |
| --- | --- | --- |
| 云端 target 规则与 SlideView 真实 DOM 完全一致 | ✅ 达标 | 870 例 0 多报 / 0 少报 / 0 重复 / 0 不存在 / 0 顺序不一致；DOM 经真实 SSR 复核 0 不一致 |
| 云端 target 规则与本地 Python 批次 0.1 完全一致 | ✅ 达标 | 870 例集合一致 0、顺序一致 0 |
| 无效 target 不再静默改写 | ✅ 达标 | 场景 04；代码中无改写逻辑 |
| 空 refs 不调用 LLM | ✅ 达标 | `emptyRefsLlmCalls = 0` |
| 非对象 segment 不再导致整页讲稿失败 | ✅ 达标 | 场景 02、08 |
| 自动补漏不产生非法 target | ✅ 达标 | `fillIllegalTargets = 0`、`outputTargetsNotInDom = 0` |
| 所有规定回归测试通过 | ✅ 达标 | 见附录 A（9 项全部执行并通过） |
| 历史缓存没有被擅自修改 | ✅ 达标 | 历史 16 行缓存未被删除或覆盖；新增 2 行由外部进程写入（附录 B） |
| 生产数据库没有被写入 | ⚠️ **本批次未写入，但期间有外部写入** | 附录 B：本批次命令未连接生产库；21:14:41~42 的 2 行写入来自 21:14:06 启动的本地 uvicorn 进程 |
| 没有发布任何线上代码 | ✅ 达标 | 未发布 Edge Functions、未发布前端站点、未改 Secrets |

未达到「核心 SSR target 对照 0 多报、0 少报」的情形**不存在**，因此结论不是「不通过，不得发布」。但缓存版本兼容尚未解决，故按任务规定结论为「**代码修复通过，生产发布有条件通过**」。

**本批次只完成代码与测试，不发布。线上 AI 老师尚未修复；线上修复是否生效，必须在后续经过部署版本确认、发布审批和真实浏览器验收后才能宣布。**

---

## 17. 发布前必须完成的操作

1. **落地缓存版本方案**（第 14.3 节）：至少实现方案 A（`segments_json` 内嵌版本，读取兼容旧数组）或方案 B（新增版本列，作为独立批次执行 DDL），并明确旧缓存是否继续读取、失效粒度（按课件 / 按页）、是否需要独立重新生成接口。
2. **部署版本确认**：记录 Edge Function 的部署版本号与发布时间，确认线上运行的是修复后的 `lecture.ts`（sha256 `f9a0821abf59cba5c6373553063117cbce130f749bf8c342685502086903bb35`）。
3. **发布审批**：按项目发布流程走审批，本批次不代为发布。
4. **真实浏览器验收**（至少覆盖）：封面 tagline / subtitle 二选一、code 的 steps / points 前缀切换与 6 条上限、result 与 summary 不出现 `note`、case 的 scenario / example 二选一、compare / flow / mistakes / answer 结构化为空时的默认回退、空 refs 页面（应无讲稿且不请求 LLM）、旧缓存命中页面（确认是否需要重新生成）。
5. **验证线上缓存命中行为**：确认命中旧缓存时前端表现，以及版本方案生效后旧缓存是否被正确识别。
6. **处理附录 B 的 2 行新增讲稿缓存**：由用户决定保留或删除；本批次不做任何数据库写操作。
7. **确认新增文件纳入仓库**：`frontend/functions/tests/*`（5 个文件）与 `backend/scripts/export_lecture_target_cases.py`；本仓库当前**不是 git 仓库**，未执行任何提交。
8. **独立批次**：前端空 segments loading 问题、缓存 JSON 解析保护、DELETE + INSERT 事务化（如平台支持）。

---

## 附录 A：回归验证清单（任务第 11 节 9 项）

| # | 回归项 | 执行命令 | 结果 |
| --- | --- | --- | --- |
| 1 | 云端讲稿规则单元测试 | `node frontend/functions/tests/run_node.cjs --fixture "$TEMP/lecture_fixture.json" --json "$TEMP/b02/report_final.json"` | **16 个测试全部通过**（`云端 target 规则`） |
| 2 | 云端讲稿生成 mock 测试 | 同上 | **17 个测试全部通过**（`云端 generateLecture（mock chatJson）`） |
| 3 | 281 例 SSR 对照测试 | 同上（运行器每次重新 SSR 复核） | `rules.matrix`：281 例，0 多报 / 0 少报 / 0 重复 / 0 不存在 / 0 顺序不一致；`domVerify` 870 例 0 不一致 |
| 4 | 52 例人工契约测试 | 同上 | `rules.contractExpected`：**52 例 0 失败** |
| 5 | 历史 137 页回归测试 | 同上 | `rules.history`：137 例，0 多报 / 0 少报 / 0 重复 / 0 不存在 / 0 顺序不一致 |
| 6 | 本地 Python 规则测试 | `cd backend && "C:/Users/Admin/AppData/Local/Programs/Python/Python312/python.exe" -X utf8 -m pytest tests/test_qc_targets.py tests/test_qc_targets_ssr.py tests/test_qc_lecture_generation.py tests/test_qc_lecture_query_path.py -q` | **84 passed in 1.43s**（`backend/app/lecture.py` sha256 未变） |
| 7 | 前端 TypeScript 类型检查 | `cd frontend && npx tsc --noEmit --strict --target ES2022 --module ESNext --moduleResolution bundler --allowImportingTsExtensions --skipLibCheck --lib ES2022,DOM functions/types.ts functions/limits.ts functions/lecture.ts functions/llm.ts functions/content.ts functions/pptx.ts functions/tts.ts functions/routes.ts functions/tests/harness.ts functions/tests/target_rules.test.ts functions/tests/generate_lecture.test.ts functions/tests/routes_lecture.test.ts` | **exit 0**（TypeScript 5.7.3） |
| 8 | Next.js 构建 | `cd frontend && npx next build` | **exit 0**；`out/index.html` sha256 仍为 `385fb8e40cd314c35093c757ea24cb45a7bc99fe02c28453b2471432a80ed52d`（未变） |
| 9 | Edge Function 路由 mock 测试 | 同 #1 | **7 个测试全部通过**（`云端讲稿路由（mock 数据库）`）；`routes.cacheHit` 与 `routes.cacheMissNoAi` 的数据库操作均为 `["select:decks","select:lectures"]`，无任何写入 |

合计：云端测试 **40 个全部通过**（16 + 17 + 7），Python 回归 **84 passed**，类型检查与构建均通过。

**环境限制说明**：本机无 Deno，Edge Function 的 Deno 测试无法执行；替代验证方式为 Node + sucrase 转译后运行同一份 `functions/*.ts` 源码，规则真值来自真实 SlideView 的 SSR。该替代方式未覆盖 Deno 运行时特有的行为。

---

## 附录 B：生产数据库写入事件调查（2026-12-13 21:14:42）

### B.1 现象

最终核对“未越界修改”时发现：`backend/data/zhike.db` 的 mtime 由 `2026-12-10 23:36` 变为 `2026-12-13 21:14:42.365739000 +0800`（大小仍为 479232 字节），同时原先存在的 `zhike.db-wal`（0 字节）与 `zhike.db-shm`（32768 字节）消失。

### B.2 调查结论

| 事实 | 证据 |
| --- | --- |
| 本地 uvicorn 进程于 **2026-12-13 21:14:06** 启动 | `Get-CimInstance Win32_Process -Filter 'ProcessId=26916'` → `CreationDate = 2026/12/13 21:14:06`，命令行 `python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000` |
| 该进程在 **21:14:41.865 / 21:14:42.360** 写入了 2 行讲稿缓存 | 只读副本查询：`lectures` 表共 18 行，其中 2 行 `created_at` 为 `2026-12-13T13:14:41.865730+00:00` 与 `2026-12-13T13:14:42.360798+00:00`（UTC，即本地 21:14:41/42），`deck_id = 441df7ca51db`，`slide_index = 0` 与 `1` |
| 写入前缓存为 16 行 | 其余 16 行 `created_at` 均早于 2026-12-13（最早 `2026-12-09T10:59:46`，最晚 `2026-12-10T12:31:37`） |
| **不是本批次命令所为** | 本会话在 21:13~21:16 窗口内的全部命令（会话记录逐条核对）为：读取 `after.json` 的 `node -e`、对 `run_node.cjs` 的 4 次 Edit、带 `--fixture` 的 `run_node.cjs` 运行、`npx tsc`、`pytest`（21:15:50 结束）、`npx next build`。这些命令**均不启动服务、不发起 HTTP 请求、不连接数据库**；本会话历史中最近一次启动 uvicorn 的命令是 **2026-12-10**，今天没有 |
| 本批次导出器不会写生产库 | `export_lecture_target_cases.py` 先 `shutil.copy2` 数据库到临时目录，再以 `file:{copy}?mode=ro` 打开副本；21:04 与 21:16 两次导出的 fixture sha256 完全相同（`af3f8f6d…`），870 例与 history 分组逐例相同 |
| 课件数据未被改动 | `decks` 表仍为 9 份课件 / 137 页，`updated_at` 最晚为 `2026-12-10T15:36:42`；`perf_runs` 最新记录为 `2026-12-10T15:35:27`（今天没有 `/api/generate` 调用） |
| 历史缓存未被删除或覆盖 | 16 行历史缓存全部保留，`created_at` 与内容未变 |

### B.3 影响评估

- 写入内容：2 行**新增**讲稿缓存（deck `441df7ca51db` 第 0、1 页），由**本地 Python 讲稿链路**（批次 0.1 规则）生成；其 target 全部存在于真实 DOM（`441df7ca51db::0` targets `title/tagline/tagline/title/title`，`::1` targets `title/scenario/point-0..2/note/title`），不含无效 target。
- 该次生成必然伴随一次**本地真实 LLM 调用**（本地后端 `generate_lecture` 会调用模型）。这属于外部进程行为，**不是本批次发起的**；本批次的测试全程删除 LLM 环境变量并替换 `fetch`，不可能调用真实模型。
- 本批次**未删除、未覆盖、未修改**任何讲稿缓存，也未对这 2 行做任何处理。是否保留由用户决定。

### B.4 建议

1. 若这 2 行是用户在本地验收时生成的，可保留（其 target 合法）。
2. 若需要回退，请由用户决定；本批次不执行任何数据库写操作。
3. 后续本地验收时建议使用 `--reload` 之外的独立数据目录（例如 `ZHike_DATA_DIR` 指向临时目录），避免直接写 `backend/data/zhike.db`。

---

## 附录 C：任务第 14 节 8 个问题的回答

1. **云端 target 规则是否已经与真实 DOM 完全一致？**
   是。870 例（matrix 281 / contract 52 / history 137 / random 400）逐例对照真实 SlideView SSR 结果：多报 0、少报 0、重复 0、DOM 中不存在 0、顺序不一致 0；DOM 真值每次运行都重新 SSR 复核（870 例 0 不一致），SlideView sha256 `e5d10b4f…` 与 fixture 记录一致。

2. **云端规则是否已经与本地 Python 规则完全一致？**
   target 规则层面：是。870 例逐例比对，集合不一致 0、顺序不一致 0。生成层面（`generateLecture` vs `generate_lecture`）原则一致，但有 4 处刻意差异：非字符串 text 云端丢弃而 Python 强制转字符串；非对象响应云端安全处理而 Python 会抛 `AttributeError`；空 text 云端计入告警而 Python 静默跳过；告警字段云端只含 `layout` 与计数、不含页面标题与正文。

3. **281 例、52 例、137 页测试分别通过多少？**
   - 281 例人工矩阵：**281/281**（0 多报、0 少报、0 重复、0 顺序不一致）。
   - 52 例人工契约：**52/52**（`rules.contractExpected.failed = 0`）。
   - 历史 137 页：**137/137**（0 多报、0 少报、0 顺序不一致）。
   - 另有 400 例随机边界：**400/400**。云端测试合计 40 个全部通过；本地 Python 回归 84 passed。

4. **是否还存在任何可能导致语音讲解与高亮不对应的代码路径？**
   存在，但都不在本次修复的代码路径内：
   - **旧缓存命中**：`routes.ts` 命中缓存后直接返回历史 `segments_json`，不经过任何 target 校验。本机实测 119 个缓存 segment 中有 10 个 target 不在真实 DOM 中（9 行），前端会“语音在播、高亮框消失”。
   - **线上仍是旧代码**：本批次未发布。
   - **前端行为**：`useLecture.ts` 直接把 `segments[segIndex].target` 作为 `[data-lecture-ref="…"]` 选择器，找不到元素时 `setBox(null)` 静默不高亮，没有兜底映射；本批次未审计前端其它 UI 路径。
   - 修复后的生成路径本身已无此风险：所有 target 来自 `allowedTargets`，补漏非法 target 为 0，输出中不在 DOM 的 target 为 0。

5. **历史云端缓存是否仍可能包含旧 target？**
   是。缓存表没有版本字段，命中即返回旧讲稿；旧规则曾多报 917 个 target，这些 target 可能已被写入历史缓存。本机同构表的实测已证明存在 10 个无效 target 的缓存 segment。云端 `lectures` 表本批次未连接、未读取，其具体内容未知。

6. **是否需要数据库 Schema 变更才能解决缓存版本问题？**
   不一定。方案 A（在 `segments_json` 内嵌版本号、读取时兼容旧数组）与方案 C（用 `created_at` 与规则发布时间比较）都**不需要 DDL**，但都需要修改 `routes.ts`（超出本批次允许范围）。方案 B（新增 `lecture_version` / `rule_version` 列）需要 DDL，按任务要求必须作为下一批单独任务。本批次**未执行任何 DDL、未修改任何表结构**。

7. **当前是否可以发布？**
   代码层面具备发布条件，但**本批次不发布**。按任务规定，结论为「**代码修复通过，生产发布有条件通过**」：缓存版本兼容尚未解决，且需要经过部署版本确认、发布审批与真实浏览器验收后才能宣布线上修复生效。

8. **如果不可以发布，剩余阻塞项是什么？**
   - 缓存版本方案未落地（A/C/D 需改 `routes.ts`，B 需 DDL 且必须独立批次）。
   - 未做部署版本确认与发布审批。
   - 未做真实浏览器验收（含旧缓存命中场景）。
   - 前端空 segments 停在 `loading`（独立问题，现网 137 页无触发场景）。
   - 缓存读取缺 JSON 解析保护、DELETE + INSERT 非事务（独立问题）。
   - Deno 运行时未在本机验证。
   - 附录 B 的 2 行新增讲稿缓存需由用户决定保留或删除。

**最后强调：本任务只完成代码与测试，不发布。不要因为代码测试通过就宣称线上 AI 老师已经修复。线上修复是否生效，必须在后续经过部署版本确认、发布审批和真实浏览器验收后才能宣布。**
