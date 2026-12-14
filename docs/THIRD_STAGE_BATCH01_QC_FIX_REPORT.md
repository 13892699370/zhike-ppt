# 智课 PPT · 第三阶段第二批 · 批次 0.1 修复与独立验收报告

- 修复日期：2026-12-11
- 规则版本：`2026-12-11.1` → `2026-12-11.2`
- 验收结论：**有条件通过**（见第八章）
- 全程未连接生产数据库写入、未调用真实 LLM、未修改云端 Edge Functions、未发布

---

## 一、修复前问题复现

### 1.1 代码审查结论（修复前，非推测）

| 编号 | 问题 | 修复前代码证据 |
| --- | --- | --- |
| H1 | 后端 `allowed_targets` 与前端真实渲染不一致，讲稿可指向页面上不存在的元素，质检 L1 随之漏检 | `backend/app/lecture.py`：按 `limits.py` 的显示上限推导 ref；无条件追加 `scenario` / `example` / `explanation` / `note`；封面同时追加 `tagline` 与 `subtitle`；正文 `title` 以 `slide.title.strip()` 判断 |
| H1-b | 讲解生成把无效 target **静默改写**为默认 target | `generate_lecture`：`if target not in allowed: target = default_target` |
| M1 | L2 的 `deck_id` 不匹配分支在真实链路不可触发（`db.list_lectures` 带 `WHERE deck_id=?`），存在被当作死代码删除隔离条件的风险 | `backend/app/qc_rules.py` 的 `check_lecture_targets` |
| M2 | 覆盖率状态不看适用对象，无事可做的检查点也计入 `executed_passed`；`unverified` 与真实检查结果无关 | `build_coverage(issues, has_lecture_rows)`：仅按 issue 计数推导状态 |
| M3 | 检查点个数与维度个数混在同一份统计里，`coverage_rate` 分母含义不明 | 同上 |
| P1 | 质检接口把内部异常文本直接返回客户端 | `backend/app/main.py`：`detail=f"质检执行失败：{e}"` |
| P6 | code 版式代码行数在 Slide 校验阶段已被裁剪到 14 行，P6 无法验证却仍被计入"通过" | `schemas.SlideCode.clamp_code` + `CODE_LINE_CAPS["code"] = 14` |

### 1.2 独立复现方法

为避免"用修复后的代码证明修复前的结论"，复现脚本把**修复前的 `allowed_targets` 源码原样恢复**（见附录 A，来源为本次会话的修改记录），放在临时目录中运行，不写入仓库：

- `C:/Users/Admin/AppData/Local/Temp/qc01/prefix_repro.py`：矩阵用例 + 历史讲稿对照
- `C:/Users/Admin/AppData/Local/Temp/qc01/history_pages_repro.py`：历史课件全页面 target 对照

前端一侧用 `react-dom/server` 渲染真实 `frontend/components/SlideView.tsx`（sucrase 转译，Node v26.2.0），只读不改。

### 1.3 复现实测结果

**（a）矩阵用例 281 例（14 种版式 × 多种字段组合）**

| 指标 | 修复前 | 修复后 |
| --- | --- | --- |
| 后端多报（ref 在 DOM 中不存在）的用例数 / ref 数 | 83 例 / 177 个 | 0 / 0 |
| 后端少报（DOM 有而 ref 缺失）的用例数 / ref 数 | 34 例 / 100 个 | 0 / 0 |

典型多报：`bullets::full` 多报 `code` / `output` / `scenario` / `example` / `explanation`；`cover::full` 多报 `subtitle`。
典型少报：`cover::bare_no_title` 少报 `title`（封面标题为空时前端仍用 deckTitle 渲染）；`code::points8` 少报 `point-3..5`（前端实际渲染 6 条，而 `POINT_CAPS["code"]` 只有 3）。

**（b）历史课件全页面（9 份课件 / 137 页，数据库只读）**

| 指标 | 修复前 | 修复后 |
| --- | --- | --- |
| 多报页数 / ref 数 | 32 页 / 37 个 | 0 / 0 |
| 少报页数 / ref 数 | 0 / 0 | 0 / 0 |

**（c）历史讲稿 107 段（16 条缓存，数据库只读）**

| 指标 | 修复前 | 修复后 |
| --- | --- | --- |
| L1 判为非法的段数 | 8 | 10 |
| 真实 DOM 中不存在但未被检出的段数（漏检） | 2 | 0 |
| DOM 中存在却被判非法的段数（误报） | 0 | 0 |

漏检的 2 段为 `4baae3dd921b` 第 16 页第 8 段、`e98ce7ec0f8a` 第 15 页第 7 段，target 均为 `note`。
这与审计报告"L1 召回 8/10 = 80%"的基线一致（10 段 DOM 缺失、修复前只检出 8 段）。

---

## 二、修改文件清单

### 2.1 本批修改的仓库文件

| 文件 | 改动 |
| --- | --- |
| `backend/app/lecture.py` | `allowed_targets` 重写为严格镜像 SlideView（新增 `_fallback_body_refs`）；`generate_lecture` 无效 target 由"静默改写"改为"丢弃 + `logger.warning` 记录"；非对象段落丢弃；页面无可高亮元素时直接返回空讲稿且不调用 LLM |
| `backend/app/qc_rules.py` | `check_deck_structured` → `run_deck_check`（返回 issues + unverified + unverified_reasons，保留兼容入口）；`check_lecture_targets` → `run_lecture_check`（返回 issues + rows_examined + segments_checked，保留兼容入口）；P6 新增 `unverified` 分支；`build_coverage` 改为基于 `check_applicability`（适用对象计数）判定状态；`deck_id` 分支补充性质说明 |
| `backend/app/qc_models.py` | `RULE_VERSION` 升至 `2026-12-11.2`；新增类型化覆盖模型（`CheckStatus` / `QCCoverageCheck` / `QCCheckSummary` / `QCDimensionSummary` / `QCCoverageRate` / `QCCoverage`），`QCReportSummary.coverage` 由 `Dict[str, Any]` 改为 `QCCoverage` |
| `backend/app/main.py` | 质检接口异常处理：不再把异常文本拼进客户端消息；区分讲解缓存读取失败（`qc_lecture_read_failed`）、检查失败（`qc_check_failed`）、报告保存失败（`qc_save_failed`）；服务端 `logger.exception` 保留完整堆栈 |
| `backend/tests/test_qc_structured.py` | P3 `ref_present` 用例按版式真实渲染修正；新增 2 个 ref_present 用例；覆盖率断言改为新的统计形状；`test_lecture_deck_mismatch_*` 更名并说明性质 |
| `backend/tests/test_qc_api.py` | 规则版本断言同步为 `2026-12-11.2` |

### 2.2 本批新增文件

| 文件 | 用途 |
| --- | --- |
| `backend/tests/target_cases.py` | H1 共享用例集：281 例矩阵 + 52 条人工写死期望的契约用例（覆盖任务书 3.4 的 17 类场景） |
| `backend/tests/test_qc_targets.py` | 60 个用例：契约相等性、无重复、ref 形状、空页面等 |
| `backend/tests/ssr/render_slideview.cjs` | 真实 SlideView 的 SSR 渲染脚本（sucrase + react-dom/server） |
| `backend/tests/test_qc_targets_ssr.py` | 4 个用例：后端 ref 与真实 DOM 逐例相等、DOM 无重复 ref、14 种版式全覆盖、用例数一致 |
| `backend/tests/test_qc_coverage.py` | 19 个用例：10 个边界场景、unverified 来自真实结果、单位一致性、类型化模型、旧报告兼容、适用对象交叉验证 |
| `backend/tests/test_qc_lecture_query_path.py` | 9 个用例：真实 SQL 链路下 deck_id 分支不可触发、不跨课件读取、各类损坏缓存均可检出 |
| `backend/tests/test_qc_lecture_generation.py` | 11 个用例：无效 target 丢弃不改写、页面无 ref 时不调用 LLM、补漏顺序等 |
| `backend/tests/test_qc_api_errors.py` | 5 个用例：错误响应不含路径 / SQL / 堆栈 / 密钥，服务端日志保留堆栈 |
| `backend/scripts/qc_differential.py` | 新旧规则随机差分（可复现种子） |
| `backend/scripts/qc_lecture_review.py` | 历史讲稿只读复核（真实 SSR 对照） |
| `docs/THIRD_STAGE_BATCH01_QC_LIMITATIONS.md` | 技术限制记录 |
| `docs/THIRD_STAGE_BATCH01_QC_FIX_REPORT.md` | 本报告 |

### 2.3 明确未修改的文件（mtime 证据，仓库非 git 仓库）

| 文件 | mtime |
| --- | --- |
| `backend/app/qc.py` | 2026-12-10T22:41:06 |
| `backend/app/db.py` | 2026-12-11T12:17:24（批次 0 阶段改动，本批未再修改） |
| `backend/app/schemas.py` | 2026-12-10T23:04:58 |
| `backend/app/limits.py` | 2026-12-10T19:33:23 |
| `frontend/components/SlideView.tsx` | 2026-12-10T20:06:36 |
| `frontend/functions/lecture.ts` | 2026-12-10T20:07:11 |
| `backend/data/zhike.db`（生产库） | 2026-12-10T23:36:43 |

本批代码与测试改动集中在 2026-12-11 12:54–13:08；技术限制文档与本报告在验收阶段补写。

---

## 三、H1 修复结果

### 3.1 修复内容

`backend/app/lecture.py::allowed_targets` 改为逐条镜像 `SlideView.tsx` 的真实渲染条件，关键差异：

- 封面：`title` 无条件渲染（内容回退到 deckTitle）；`tagline` 与 `subtitle` **只渲染一个**（tagline 优先）。
- 正文页：`title` 仅在 `slide.title` 非空时渲染。
- 各版式只追加该版式真正渲染的字段（如 `objectives` 不渲染 `scenario`、`compare` 不渲染 `example`）。
- 切片数量以 SlideView 为准，不再使用 `limits.py`（例如 `code` 版式无 `steps` 时前端渲染 6 条要点，而 `POINT_CAPS["code"]` 只有 3）。
- `code` 版式 `items = steps.length ? steps : points`，ref 前缀随之在 `step-` / `point-` 之间切换。
- 结构化内容为空的版式（compare / flow / mistakes / answer）会 break 到默认要点渲染，回退 ref 为 `point-0..4` + `note`。

讲解生成（`generate_lecture`）：

- 无效 target **丢弃并记录**（`logger.warning("页面《%s》丢弃 %d 段无效 target：%s")`），不再改写成其他 target。
- 非对象段落丢弃；页面没有任何可高亮元素时直接返回空讲稿，**不调用 LLM**（由质检 L2 报告该页没有讲稿）。

### 3.2 验证结果

| 验证项 | 结果 |
| --- | --- |
| 矩阵用例 vs 真实 SSR（281 例） | 281/281 完全一致；多报 0、漏报 0、DOM 重复 ref 0 |
| 52 条人工契约用例（req01–req17 及补充） | 全部通过（期望值按 SlideView 逐条推导，不从实现反推） |
| 历史课件 137 页 | 多报 0、漏报 0 |
| 历史讲稿 107 段 | L1 检出 10/10，漏检 0，误报 0（修复前 8/10） |
| 讲解生成 | 无效 target 全部丢弃且有告警；无 ref 页面不调用 LLM；生成结果 target 全部落在该页允许集合内 |

---

## 四、M1–M3 修复结果

### M1：讲解缓存的 deck_id 隔离

- **未删除** `db.list_lectures` 的 `WHERE deck_id=?` 条件，SQL 查询范围未扩大。
- `run_lecture_check` 的 deck_id 分支保留，并在 docstring 中明确它是**传入数据校验**（防止未来其他调用方传入别的课件缓存），不是当前 SQL 链路可检测的异常。
- `backend/tests/test_qc_lecture_query_path.py` 用临时数据库（d1 / d2 两份课件）验证：
  - 真实查询路径只返回请求课件的行，deck_id 分支**永不触发**；
  - 检查一份课件不会读取另一份课件的缓存；
  - 页码越界、JSON 不可解析、非数组、空数组、非对象段落、无效 target 均可检出。

### M2：覆盖率状态不再空洞通过

- 新增 `check_applicability`：按与判定条件一一对应的口径统计每个检查点的适用对象数；0 表示无事可做。
- `run_deck_check` / `run_lecture_check` 返回实际检查过的对象数量与 `unverified` 计数及原因。
- 状态判定改为：`not_applicable`（适用对象为 0）、`executed_with_issues`、`executed_passed`、`unverified`（有适用对象但无法完成有效验证）。
- `unverified` 来自真实检查结果：code 版式 14 行代码 → P6 记为 `unverified` 并写明"代码内容在 Slide 校验阶段已被裁剪到 14 行，原始行数不可知"；result 版式 12 行（上限 8）→ 正常报告 P6 问题。
- `tests/test_qc_coverage.py` 覆盖 10 个边界场景（空课件、仅封面、无封面、仅正文、无讲解缓存、全部越界、全部不可解析、无可检查段落、有适用对象且通过、有适用对象且有问题），并交叉验证"任何产生问题的检查点，其适用对象数必须 > 0"。

### M3：统计单位分离与类型化

- `check_summary`（单位：检查点个数）与 `dimension_summary`（单位：维度个数）分离。
- `coverage_rate` 显式给出 `definition` 字段说明分母与分子含义，并声明"这不是质量评分"。
- `coverage` 由 `Dict[str, Any]` 改为类型化 `QCCoverage`；模型使用 `extra="allow"` 与全默认值，**旧报告仍可通过校验**（有专门用例验证）。

---

## 五、新旧规则兼容报告

| 对照 | 旧规则问题数 | 新引擎问题数 | 不一致 |
| --- | --- | --- | --- |
| 4000 份随机课件（seed 20261211） | 93381 | 93381 | 计数 0 / 页面归属 0 / 细节 0 / 未归类旧消息 0 |
| 27 份基准课件（`bench_results`） | 0 | 0 | 文件不一致 0 |
| 9 份历史课件（只读） | 43 | 43 | 逐份一致 |

- 4000 份差分中 23 条规则全部被触发，覆盖面充分。
- 耗时（同一台机器两次采样）：
  - 本次：旧 189.91 ms / 0.0475 ms 每份；新 943.91 ms / 0.236 ms 每份（约 5.0×）。
  - 早前一次：旧 0.0526 ms 每份；新 0.2555 ms 每份（约 4.9×）。
  - 差异来自结构化 Issue 与证据对象的构造（批次 0 引入的结构化引擎），本批**未单独 A/B 拆分**其中的增量；绝对值 0.24 ms/份，对接口耗时影响可忽略（见第六章接口实测）。
- 规则版本由 `2026-12-11.1` 升至 `2026-12-11.2`，历史报告不会被误认为与当前规则一致。

---

## 六、测试结果

### 6.1 单元与集成测试

```
246 passed, 1 warning in 11.34s
```

- 0 failed、0 skipped（SSR 相关用例真实执行，未跳过）。
- 唯一警告为 starlette TestClient 的 anyio 弃用警告，与本批改动无关。
- 批次 0 验收时全套为 135 passed。

| 测试文件 | 用例数 |
| --- | --- |
| `tests/test_qc_targets.py`（新增） | 60 |
| `tests/test_qc_targets_ssr.py`（新增） | 4 |
| `tests/test_qc_coverage.py`（新增） | 19 |
| `tests/test_qc_lecture_query_path.py`（新增） | 9 |
| `tests/test_qc_lecture_generation.py`（新增） | 11 |
| `tests/test_qc_api_errors.py`（新增） | 5 |
| `tests/test_qc_structured.py`（含本批新增 2 个） | 53 |
| `tests/test_qc_api.py` | 10 |
| `tests/test_qc_db.py` | 8 |

### 6.2 真实 FastAPI 临时环境实测

环境：临时数据目录 `C:/Users/Admin/AppData/Local/Temp/qc01/live2`，`uvicorn` 真实启动于 `127.0.0.1:8765`，**未连接生产数据库**。
合成数据：`live_ok`（11 页合规课件）、`live_bad`（第 2 页标题被清空，并写入 2 页讲解缓存）。

| 请求 | 结果 |
| --- | --- |
| `POST /api/decks/live_ok/qc` | HTTP 200，issue_count 0，rule_version `2026-12-11.2`，duration_ms 2.947；check_summary 25/21/0/4/0/0；dimension_summary 9/5/0/4；coverage_rate 21/21 = 1.0（status `computed`） |
| `POST /api/decks/live_bad/qc` | HTTP 200，issue_count 3（P4×1、L1×2），duration_ms 3.207 |
| `GET /api/qc/{report_id}` | HTTP 200，返回 3 条 issue，字段完整（含 `ref` / `ref_present`） |
| 不支持的 mode | HTTP 400 `unsupported_mode` |
| 未知课件 | HTTP 404 `not_found` |
| 未知报告 | HTTP 404 `not_found` |
| 重复 `GET` 报告 | 前后数据库计数完全一致（只读） |
| 10 次并发 `POST` | 全部 HTTP 200；report_id 10 个互不重复；issue_count 全部一致 |

并发耗时（服务端 `duration_ms`）：首轮 4.102–60.167 ms（均值 35.999），稳态 3.385–65.219 ms（均值 37.765）。
串行 10 次客户端往返：均值 14.38 ms（13.42–15.42），其中服务端 `duration_ms` 约 3 ms，其余为 HTTP 与线程调度开销。

### 6.3 数据库安全实测

| 项目 | 结果 |
| --- | --- |
| `decks` 表 | 2 行，内容与 `updated_at` 逐字段未变 |
| `lectures` 表 | 2 行，内容未变 |
| `perf_runs` | 全程 0 行（质检不写性能表） |
| `qc_reports` / `qc_issues` | 0 → 22 / 0 → 63（仅新增质检报告） |
| 生产库 | 主库文件 mtime 保持 2026-12-10T23:36:43（479232 字节）；decks 9 / lectures 16 / perf_runs 42 未变；`PRAGMA integrity_check` = ok；`zhike.db-wal` 为 0 字节（无待写入事务） |

补充说明：只读复核使用 `file:...?mode=ro` 打开生产库。SQLite 在 WAL 模式下，只读连接也会读写共享内存索引文件 `zhike.db-shm`
（用于读锁），因此该文件的 mtime 会随每次只读连接更新（最近一次 2026-12-11T13:18:52）。
这不涉及任何数据写入：主库文件未变、WAL 为空、行数与内容未变、完整性检查通过。


### 6.4 并发耗时归因（实测）

| 场景 | 耗时 |
| --- | --- |
| 规则引擎单线程 | 0.121 ms（0.094–0.275） |
| 规则引擎 10 线程并发（不碰数据库） | 0.16 ms（0.104–0.218） |
| 规则引擎 + 讲解缓存 SQL，10 线程并发 | 11.35 ms（3.019–19.408） |

结论：规则引擎本身在并发下几乎不膨胀；并发耗时上升来自 `backend/app/db.py` 的 `_session()` 进程级互斥锁（读写全部串行）。
该文件不在本批修改范围，未作改动，详见技术限制文档第 3 节。

### 6.5 未执行项

- 未运行前端构建（本批无前端代码变更，`SlideView.tsx` 与 `frontend/functions/lecture.ts` 均未修改）。
- 未进行线上发布、未修改 Secrets 或环境变量、未执行任何生产数据库迁移。

---

## 七、已知限制

完整记录见 `docs/THIRD_STAGE_BATCH01_QC_LIMITATIONS.md`，要点：

1. **P6 在 code 版式上无法验证**：代码在 Slide 校验阶段已被裁剪到 14 行，而该版式上限正好是 14 行，"刚好 14 行"无法区分合规与被裁剪。现状如实标记为 `unverified` 并写明原因，不伪造通过；`result`（8 行）与 `case`（10 行）仍可正常检出。任务书 8.1 明确禁止修改 `clamp_code` 与行数上限，未来建议是在裁剪前保留原始行数（详见限制文档第 1 节）。
2. **云端 Edge Function `frontend/functions/lecture.ts` 仍存在同类缺陷**：其 `allowedTargets` 仍是批次 0 之前的逻辑（无条件追加 `scenario` / `example` / `explanation` / `note`、封面同时给 `tagline` 与 `subtitle`），且第 220 行会把无效 target 静默改写为默认 target。本批按任务要求未修改云端函数。
3. **并发耗时受 `db._session()` 全局锁影响**（见 6.4）。
4. **覆盖边界**：已实现 25 个检查点 / 5 个维度；`knowledge_accuracy`、`teaching_method`、`visual_review`、`lecture_semantic_quality` 4 个维度未实现，在 coverage 中显式标记 `not_implemented`。规则检查不等于 AI 教学质量评估。
5. **SSR 对照只验证 `data-lecture-ref` 的存在性与唯一性**，不验证文字溢出、字号、配色等视觉问题。
6. **新旧引擎耗时差未单独拆分本批增量**（见第五章）。

---

## 八、最终验收结论

### 结论：**有条件通过**

H1、M1、M2、M3、P1 均已修复并通过独立验证：

- 后端 target 与前端真实 DOM 在 281 个矩阵用例与 137 个历史页面上完全一致（多报 0、漏报 0）；
- 历史 107 段讲稿的 L1 检出由 8/10 提升到 10/10，漏检 0、误报 0；
- 讲解生成不再静默改写无效 target；
- 覆盖率状态不再空洞通过，`unverified` 来自真实检查结果，统计单位分离且类型化；
- 4000 份随机课件差分 0 不一致，27 份基准课件与 9 份历史课件新旧结果完全一致；
- 全套 246 个测试通过；真实 FastAPI 临时环境接口、错误码、并发与数据库安全均实测通过；生产库未被写入。

### 通过条件

1. **云端讲稿链路需另开批次修复**：若线上讲稿由 `frontend/functions/lecture.ts` 生成，其 `allowedTargets` 与"静默改写无效 target"的行为仍与本地后端不一致，本报告的一致性结论仅覆盖本地后端链路与数据库中已有缓存的质检。
2. **P6 在 code 版式上保持 `unverified`**：在引入"裁剪前检测"之前，不得把该版式的 P6 记为通过，也不得据此宣称代码行数已全部合规。
3. **并发耗时结论以现有锁模型为准**：如后续需要并发性能优化，应单独评估并压测，不得在本批范围内改动 `db.py`。

### 未完成 / 未验证范围

- 未修改云端 Edge Functions（任务禁止），因此云端链路的 target 一致性**未验证**。
- 未执行前端构建与线上发布（任务禁止）。
- 未对生产数据库执行任何迁移；生产库中尚无 `qc_reports` / `qc_issues` 表，将由 `db.init_db()` 的 `CREATE TABLE IF NOT EXISTS` 在服务启动时创建。
- 新旧引擎耗时差中属于本批的增量未单独 A/B 测量。

---

## 附录 A：修复前的 `allowed_targets` 源码（用于复现）

```python
def allowed_targets(slide: Slide) -> List[str]:
    refs = ["title"] if slide.title.strip() else []
    if slide.layout == "cover":
        if slide.tagline:
            refs.append("tagline")
        if slide.subtitle:
            refs.append("subtitle")
        return refs
    if slide.scenario:
        refs.append("scenario")
    if slide.example:
        refs.append("example")
    if slide.explanation:
        refs.append("explanation")

    show_points = POINT_CAPS.get(slide.layout, 5)
    if slide.layout == "code" and slide.steps:
        show_points = 0  # 代码页有逐行解析时不再显示要点
    refs += [f"point-{i}" for i in range(min(len(slide.points), show_points))]

    step_cap = STEP_CAPS.get(slide.layout)
    if step_cap:
        refs += [f"step-{i}" for i in range(min(len(slide.steps), step_cap))]
    if slide.layout == "flow":
        refs += [f"step-{i}" for i in range(min(len(slide.flow), FLOW_CAP))]
    if slide.layout == "compare" and slide.compare and slide.compare.rows:
        refs += [f"row-{i}" for i in range(min(len(slide.compare.rows), ROW_CAP))]
    if slide.layout == "mistakes":
        refs += [f"row-{i}" for i in range(min(len(slide.mistakes), MISTAKE_CAP))]
    if slide.layout == "answer":
        refs += [f"row-{i}" for i in range(min(len(slide.solutions), SOLUTION_CAP))]

    if slide.code:
        refs.append("code")
        if slide.code.output:
            refs.append("output")
    if slide.note:
        refs.append("note")
    return refs
```

## 附录 B：复现命令

```bash
cd F:/tz/backend
PY="/c/Users/Admin/AppData/Local/Programs/Python/Python312/python.exe -X utf8"

$PY -m pytest -q                                             # 246 passed
$PY scripts/qc_differential.py --seed 20261211 --count 4000   # 新旧规则差分
$PY scripts/qc_regression.py                                  # 历史课件 + 27 份基准课件（只读）
$PY scripts/qc_lecture_review.py                              # 历史 107 段讲稿只读复核
$PY "C:/Users/Admin/AppData/Local/Temp/qc01/prefix_repro.py"         # 修复前复现（矩阵 + 历史讲稿）
$PY "C:/Users/Admin/AppData/Local/Temp/qc01/history_pages_repro.py"  # 修复前复现（历史 137 页）
```
