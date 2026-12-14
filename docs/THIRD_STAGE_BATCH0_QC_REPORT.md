# 智课 PPT · 第三阶段第二批 · 批次 0 开发报告

> 结构化教学质量规则引擎 + 只读质检接口 + 历史课件回归测试

- 报告生成日期：2026-12-11
- 规则版本（`rule_version`）：`2026-12-11.1`
- 工作目录：`F:\tz`
- 本报告所有数字均来自本次真实运行输出，未做任何估算或补齐。

> **重要声明：本批只实现确定性规则检查，不代表已经实现完整的 AI 教学质量评价系统。**
> 本批不调用 LLM、不输出任何质量评分或等级、不修复任何问题。六维度智能检查、知识准确性判断、
> 教学方法评估、视觉审查、讲稿语义质量评估均**未实现**，报告中一律记为"未实现"，不计为通过。

---

## 1. 本批开发摘要

批次 0 的目标是把已有的 23 条确定性质检规则从"返回字符串列表"升级为"结构化 Issue"，
并新增讲解缓存 target 合法性检查、只读质检接口、质检数据表和自动化测试。

实际完成情况：

| 目标 | 状态 | 说明 |
| --- | --- | --- |
| 23 条确定性规则升级为结构化 Issue | 已完成 | 旧 `qc.check_deck` 触发条件逐条对齐，9 份历史课件与 27 份基准课件上旧/新问题数完全一致 |
| 新增讲解缓存 target 合法性检查 | 已完成 | 实现 L1（target 不存在）、L2（讲解缓存不可用）两条规则 |
| 新增只读质检接口 | 已完成 | `POST /api/decks/{deck_id}/qc`、`GET /api/qc/{report_id}` |
| 新增质检报告与问题记录表 | 已完成 | `qc_reports`、`qc_issues`，未改动 `decks`/`lectures`/`perf_runs` |
| 结构化规则引擎自动化测试 | 已完成 | 新增 72 个测试，全部通过 |
| 历史 9 份课件只读回归 | 已完成 | 旧规则 43 条 / 新引擎 43 条 / 非法 target 8 条 |
| 完整开发报告与测试证据 | 已完成 | 即本文件 |

**实现检查点数量为 25 个，而不是任务书中提到的 24 个。**
原因：讲解缓存检查需要区分两类问题——"target 指向的页面元素不存在"（L1）与"讲解缓存本身不可用"
（deck_id 不匹配、页面索引越界、JSON 无法解析、segments 不是列表、segments 为空）（L2）。
如果把这些情况并入 L1，会把"缓存坏了"误报成"高亮目标写错了"，前端无法区分是否需要重新生成讲稿。
因此拆成两条规则，实际实现 23 + 2 = 25 个检查点。未为了凑数合并，也未为了凑数新增规则。

**本批不产生任何 `critical` 级别问题。**
确定性规则只能发现结构性与完整性问题（缺标题、缺练习页、代码超行、target 不存在等），
无法判断知识是否讲错、教学方法是否合适。所有规则严重度上限为 `major`。

---

## 2. 实际修改文件清单

本仓库**不是 git 仓库**（`git status` 返回 `fatal: not a git repository`），
因此任务书要求的"使用 git diff 检查改动范围"无法执行。改用文件修改时间（mtime）作为改动范围证据。

### 2.1 新增文件

| 文件 | mtime | 作用 |
| --- | --- | --- |
| `backend/app/qc_models.py` | 12-11 12:16 | 结构化 Issue / 报告 / 请求响应模型 |
| `backend/app/qc_rules.py` | 12-11 12:22 | 结构化规则引擎（25 个检查点） |
| `backend/tests/test_qc_structured.py` | 12-11 12:23 | 规则引擎测试（50 个） |
| `backend/tests/test_qc_db.py` | 12-11 12:19 | 数据库新增表测试（8 个） |
| `backend/tests/test_qc_api.py` | 12-11 12:19 | 质检接口测试（10 个） |
| `backend/tests/test_qc_readonly.py` | 12-11 12:19 | 只读安全测试（4 个） |
| `backend/scripts/qc_regression.py` | 12-11 12:20 | 只读历史回归 / 基准对照 / 接口回归脚本 |
| `docs/THIRD_STAGE_BATCH0_QC_REPORT.md` | 本文件 | 本报告 |

### 2.2 修改文件

| 文件 | mtime | 改动内容 |
| --- | --- | --- |
| `backend/app/db.py` | 12-11 12:17 | `init_db()` 中新增 `qc_reports`/`qc_issues` 两张表及三个索引；新增 `list_lectures()`、`save_qc_report()`、`get_qc_report()` 三个函数。既有表结构与既有函数未改动 |
| `backend/app/main.py` | 12-11 12:17 | 新增两个只读质检接口；新增 `time`、`uuid4`、`ValidationError`、`qc_models`、`qc_rules` 导入。既有接口与生成流程未改动 |

### 2.3 明确未修改的文件（mtime 仍为 12-10）

`app/qc.py`(22:41)、`app/generator.py`(22:40)、`app/prompts.py`(20:04)、`app/ppt_builder.py`(20:16)、
`app/lecture.py`(22:14)、`app/schemas.py`(23:04)、`app/llm.py`(22:20)、`app/jobs.py`(22:32)、
`app/perf.py`(23:11)、`app/config.py`(22:11)、`app/limits.py`(19:33)、`app/tts.py`(19:34)，
以及全部原有测试文件与整个 `frontend/` 目录。

`app/qc.py` 是刻意不动的：它是生成流程的质检入口，保持原样意味着生成链路零风险，
本批规则引擎只读取它的 `TRUNCATED` 常量与 `_substance` 函数，不修改其行为。

---

## 3. 新增 Issue 数据结构

定义在 `backend/app/qc_models.py`，全部使用 `extra="forbid"`，禁止未知字段。

### 3.1 `QCIssue` 字段

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `issue_id` | str | 报告内唯一，格式 `{check}-{序号:03d}`，如 `P4-001`、`L1-007` |
| `report_id` | str | 所属报告 ID |
| `deck_id` | str \| None | 课件 ID |
| `dimension` | enum | `structure` / `content` / `page` / `code` / `lecture` |
| `check` | str | 检查点编号（P1–P6、C1–C10、D1、S1–S6、L1–L2） |
| `severity` | enum | `critical` / `major` / `minor` |
| `status` | enum | `confirmed`（规则命中即确认，不存在"待确认"） |
| `source` | 枚举，仅 `"rule"` | 本批只有规则来源；出现 `llm` 会被模型校验拒绝 |
| `page_index` | int \| None | 0 基页面序号；整份级问题为 None |
| `ref` | str \| None | 页面上真实存在的 `data-lecture-ref` 名称 |
| `ref_present` | bool \| None | 该 ref 是否真实存在于页面；`False` 表示前端不能尝试高亮 |
| `what` | str | 问题是什么 |
| `evidence` | `IssueEvidence` | 证据对象，见 3.2 |
| `why` | str | 为什么这是问题 |
| `suggestion` | str | 修改建议（仅建议，不执行） |
| `fix_level` | enum | 本批全部为 `confirm`（需人工确认后修改） |
| `confidence` | float | 规则命中恒为 `1.0` |
| `rule_id` | str | 如 `qc.rule.missing_slide_title` |
| `rule_version` | str | `2026-12-11.1` |

`ref_present` 是本批新增的关键字段：它让前端在渲染问题列表时能区分
"可以高亮定位的问题"与"目标元素本身不存在、无法高亮的问题"，避免高亮凭空消失。

### 3.2 `IssueEvidence` 证据类型

`type` 取值与必填约束由 `model_validator` 强制，不满足直接抛 `ValueError`：

| type | 必填字段 | 约束 |
| --- | --- | --- |
| `text_quote` | `quote` | 必须非空，防止伪造原文引用 |
| `missing_field` | `field` | **禁止**携带 `quote`，防止把"缺字段"伪装成"有原文" |
| `limit_exceeded` | `limit` | 必须给出上限值 |
| `duplicate` | `other_page_index` + `quote` | 必须指出与哪一页重复 |
| `structural` | 无 | 整份结构类问题 |
| `invalid_target` | `allowed_targets` | 必须给出该页真实可用的 target 列表 |

可选字段：`field` / `actual_value` / `expected` / `quote` / `limit` / `actual` /
`other_page_index` / `allowed_targets` / `segment_index` / `note`。

### 3.3 报告模型

- `QCCheckRequest`：`mode: str = "rule_only"`。
- `QCReportSummary`：report_id、deck_id、deck_fingerprint、mode、status、issue_count、
  duration_ms、created_at、rule_version、coverage、summary。
- `QCReportDetail(QCReportSummary)`：追加 `issues: List[QCIssue]`。

### 3.4 覆盖率口径

`coverage` 明确区分五类状态，**未实现与无法验证的项一律不计为通过**：

```json
"status_summary": {
  "executed_passed": 23,
  "executed_with_issues": 2,
  "not_applicable": 0,
  "not_implemented": 4,
  "unverified": 0
}
```

`unimplemented_dimensions` 固定列出：`knowledge_accuracy`、`teaching_method`、
`visual_review`、`lecture_semantic_quality`。`llm_checks` 恒为 `0`。

---

## 4. 23 条规则映射表

旧规则来自 `app/qc.py::check_deck`，新规则来自 `app/qc_rules.py::RULE_SPECS`。
新引擎的触发条件与旧引擎逐条对齐，不新增、不放宽、不收紧判定。

| 新编号 | rule_id | 维度 | 严重度 | 旧 `check_deck` 文案 | 触发条件 |
| --- | --- | --- | --- | --- | --- |
| P1 | `qc.rule.cover_missing_tagline` | page | minor | `{tag}：封面缺少 tagline 一句话核心介绍` | 封面页 `tagline` 为空 |
| P2 | `qc.rule.cover_missing_title` | page | major | `{tag}：封面缺少标题` | 封面页 `title` 与课件 `title` 均为空 |
| P3 | `qc.rule.text_truncated` | page | minor | `{tag}：{field} 超过 {limit} 字被截断…` | 非封面页某文本字段以 `…` 结尾 |
| P4 | `qc.rule.missing_slide_title` | page | major | `第{i}页：缺少页面标题 title…` | 非封面页 `title.strip()` 为空 |
| P5 | `qc.rule.points_exceed_cap` | page | minor | `{tag}：要点 {n} 条，超过该版式可显示的 {cap} 条…` | `len(points) > POINT_CAPS[layout]` |
| P6 | `qc.rule.code_lines_exceed_cap` | page | minor | `{tag}：代码 {n} 行，超过该版式可显示的 {cap} 行…` | 代码行数 > `CODE_LINE_CAPS[layout]` |
| C1 | `qc.rule.empty_content` | content | major | `{tag}：内容空洞，只有标题或要点过少…` | `_substance(slide) < 2` |
| C2 | `qc.rule.code_missing_steps` | content | major | `{tag}：缺少逐行解析 steps（至少3条）` | `layout=code` 且 `len(steps) < 3` |
| C3 | `qc.rule.concept_missing_example` | content | major | `{tag}：概念页缺少具体例子 example` | `layout=concept` 且 `example` 为空 |
| C4 | `qc.rule.answer_missing_solutions` | content | major | `{tag}：答案解析页缺少 solutions` | `layout=answer` 且 `len(solutions) < 1` |
| C5 | `qc.rule.compare_missing_rows` | content | major | `{tag}：对比页缺少 compare.rows 对照表内容` | `layout=compare` 且无 rows |
| C6 | `qc.rule.flow_missing_steps` | content | major | `{tag}：流程页缺少 flow 步骤` | `layout=flow` 且 `flow` 为空 |
| C7 | `qc.rule.mistakes_missing_items` | content | major | `{tag}：常见错误页缺少 mistakes 内容` | `layout=mistakes` 且 `mistakes` 为空 |
| C8 | `qc.rule.bullets_missing_points` | content | major | `{tag}：要点页缺少 points 内容` | `layout=bullets` 且 `points` 为空 |
| C9 | `qc.rule.duplicate_explanation` | content | minor | `{tag}：explanation 与第{n}页重复` | `explanation` 与前面某页完全相同 |
| C10 | `qc.rule.duplicate_points` | content | minor | `{tag}：要点与第{n}页完全重复` | ≥2 条要点的拼接串与前面某页相同 |
| D1 | `qc.rule.code_missing_output` | code | major | `{tag}：代码缺少运行结果 output` | `layout∈{code,result,case}` 且 `code.output` 为空 |
| S1 | `qc.rule.missing_exercise_page` | structure | major | `整份课件缺少课堂练习页（exercise）` | 全篇无 `exercise` 版式 |
| S2 | `qc.rule.missing_answer_page` | structure | major | `整份课件缺少答案解析页（answer）` | 全篇无 `answer` 版式 |
| S3 | `qc.rule.exercise_not_followed_by_answer` | structure | major | `第{i}页练习后未紧跟答案解析页` | 练习页下一页不是答案页 |
| S4 | `qc.rule.question_answer_count_mismatch` | structure | major | `第{i}页练习 {nq} 题，但第{i+1}页答案只有 {na} 题…` | 练习题数与答案数均非 0 且不相等 |
| S5 | `qc.rule.last_page_not_summary` | structure | minor | `最后一页不是课程总结（summary）` | 末页版式不是 `summary` |
| S6 | `qc.rule.missing_concept_or_case_page` | structure | major | `整份课件缺少概念讲解或实例演示页` | 全篇无 `code`/`case`/`concept` 版式 |

新增 2 条讲解规则（不在旧 23 条之内）：

| 新编号 | rule_id | 维度 | 严重度 | 说明 |
| --- | --- | --- | --- | --- |
| L1 | `qc.rule.lecture_invalid_target` | lecture | major | 讲稿某段的 `target` 不在该页 `allowed_targets` 中 |
| L2 | `qc.rule.lecture_cache_unusable` | lecture | major（空 segments 降为 minor） | 讲解缓存本身不可用，见第 5 章 |

合计 **25 个检查点**，全部 `fix_level="confirm"`，全部 `confidence=1.0`。

**测试断言**：`test_implemented_checks_cover_all_23_old_rules` 断言
`len(IMPLEMENTED_CHECKS) == 25` 且 `rule_id` 去重后仍为 25。

---

## 5. 讲解 target 检查实现

### 5.1 判定依据

唯一权威来源是 `app/lecture.py::allowed_targets(slide)`——它返回页面上真实渲染出的
`data-lecture-ref` 名称列表，与前端 `SlideView` 的渲染逻辑同源。规则引擎直接复用该函数，
不自行推断页面元素，避免出现"引擎认为存在、页面上其实没有"的偏差。

可用的 ref 名称：`title` / `tagline` / `subtitle` / `scenario` / `example` / `explanation` /
`point-N` / `step-N` / `row-N` / `code` / `output` / `note`。
`en_title`、`category`、`level` 三个字段没有 ref，因此相关问题一律 `ref=None`。

### 5.2 L1：target 不存在

逐条读取 `lectures` 表的 `segments_json`，对每个 segment 的 `target`：

- 字段缺失或为空 → L1
- `target` 不在 `allowed_targets(slide)` 中 → L1

L1 问题固定 `ref=None`、`ref_present=None`（问题本身就是"目标不存在"，没有可高亮的元素），
证据中携带 `actual_value`（实际写的 target）、`allowed_targets`（该页真实可用列表）、
`segment_index`（第几段）、`field`（如 `lectures[1].segments[0].target`）。

真实样例（历史课件 `e98ce7ec0f8a` 第 2 页第 1 段）：

```json
{
  "issue_id": "L1-001",
  "dimension": "lecture",
  "check": "L1",
  "severity": "major",
  "page_index": 1,
  "ref": null,
  "ref_present": null,
  "what": "第2页第1段讲稿的 target「title」在该页不存在",
  "evidence": {
    "type": "invalid_target",
    "field": "lectures[1].segments[0].target",
    "actual_value": "title",
    "allowed_targets": ["scenario", "point-0", "point-1", "point-2", "note"],
    "segment_index": 0,
    "note": "target 不在 allowed_targets 中"
  },
  "rule_id": "qc.rule.lecture_invalid_target",
  "rule_version": "2026-12-11.1"
}
```

### 5.3 L2：讲解缓存不可用

以下情况属于缓存本身不可用，报 L2 而不是 L1：

| 情况 | page_index | 严重度 |
| --- | --- | --- |
| `lectures.deck_id` 与被检课件不一致 | 该行 slide_index | major |
| `slide_index` 超出课件页数 | 该行 slide_index | major |
| `segments_json` 无法解析 | 该行 slide_index | major |
| 解析结果不是列表 | 该行 slide_index | major |
| 解析结果为空列表 | 该行 slide_index | **minor**（有缓存但无内容，影响面小于缓存损坏） |

### 5.4 只读约束

`check_lecture_targets()` 只接收内存中的 `slides` 与已读出的 `lecture_rows`，
不写数据库、不删除缓存、不重新生成讲稿。任务书明确要求的
"不能因为 target 非法而自动删除或修改讲解缓存"在本批通过代码结构保证：
函数签名中不存在任何写操作入口，测试 `test_qc_readonly.py` 对讲稿行数与内容做了前后快照比对。

---

## 6. 数据库新增表结构

在 `app/db.py::init_db()` 的 `executescript` 中追加，使用 `CREATE TABLE IF NOT EXISTS`，
对已有数据库是纯增量升级，不删除、不重建、不改写任何历史数据。

```sql
CREATE TABLE IF NOT EXISTS qc_reports (
    report_id TEXT PRIMARY KEY,
    deck_id TEXT NOT NULL,
    deck_fingerprint TEXT NOT NULL,
    mode TEXT NOT NULL,
    status TEXT NOT NULL,
    rule_version TEXT NOT NULL DEFAULT '',
    summary_json TEXT NOT NULL,
    coverage_json TEXT NOT NULL,
    issue_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    duration_ms REAL
);
CREATE INDEX IF NOT EXISTS idx_qc_reports_deck ON qc_reports(deck_id, created_at DESC);

CREATE TABLE IF NOT EXISTS qc_issues (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_id TEXT NOT NULL,
    issue_id TEXT NOT NULL,
    deck_id TEXT,
    dimension TEXT NOT NULL,
    check_code TEXT NOT NULL,
    severity TEXT NOT NULL,
    status TEXT NOT NULL,
    source TEXT NOT NULL,
    page_index INTEGER,
    ref TEXT,
    ref_present INTEGER,
    evidence_json TEXT NOT NULL,
    what TEXT NOT NULL,
    why TEXT NOT NULL,
    suggestion TEXT NOT NULL,
    fix_level TEXT NOT NULL,
    confidence REAL NOT NULL,
    rule_id TEXT NOT NULL,
    rule_version TEXT NOT NULL,
    UNIQUE (report_id, issue_id)
);
CREATE INDEX IF NOT EXISTS idx_qc_issues_report ON qc_issues(report_id);
CREATE INDEX IF NOT EXISTS idx_qc_issues_severity ON qc_issues(report_id, severity, page_index);
```

新增函数：

- `list_lectures(deck_id)`：返回该课件的讲解行（含原始 `segments_json`），只读。
- `save_qc_report(report, issues)`：单个 `_session()` 事务内写入报告与全部问题；
  遇到 `IntegrityError`（如 `issue_id` 重复）整批回滚，不会留下半份报告。
- `get_qc_report(report_id)`：返回报告 + 问题列表，报告不存在时返回 `None`。

**未改动**：`decks`、`lectures`、`perf_runs` 三张表的结构与数据。QC 运行记录不写入 `perf_runs`，
避免污染第一批生成性能统计（接口测试 `test_qc_api.py` 对此有断言）。

---

## 7. 两个 API 的请求与响应示例

以下全部为**真实运行输出**（临时数据库副本 + `TestClient`，见第 12 章）。

### 7.1 `POST /api/decks/{deck_id}/qc`

请求：

```http
POST /api/decks/e98ce7ec0f8a/qc
Content-Type: application/json

{"mode": "rule_only"}
```

响应（HTTP 200，`coverage.checks` 共 25 项，此处仅展示前 3 项）：

```json
{
  "report_id": "qc_8ca9352988394c95",
  "deck_id": "e98ce7ec0f8a",
  "deck_fingerprint": "sha256:f8a88f7ed2a9edad9b997347e79eada499f9f91fd2239d9875d27fefce7e2a5a",
  "mode": "rule_only",
  "status": "completed",
  "issue_count": 21,
  "duration_ms": 3.411,
  "created_at": "2026-12-11T04:23:51.097585+00:00",
  "rule_version": "2026-12-11.1",
  "coverage": {
    "implemented_checks": 25,
    "rule_checks": 25,
    "llm_checks": 0,
    "unimplemented_dimensions": [
      "knowledge_accuracy",
      "teaching_method",
      "visual_review",
      "lecture_semantic_quality"
    ],
    "status_summary": {
      "executed_passed": 23,
      "executed_with_issues": 2,
      "not_applicable": 0,
      "not_implemented": 4,
      "unverified": 0
    },
    "checks_count": 25,
    "checks_sample": [
      {"check": "P1", "rule_id": "qc.rule.cover_missing_tagline", "dimension": "page",
       "name": "封面缺少 tagline", "status": "executed_passed", "issue_count": 0},
      {"check": "P2", "rule_id": "qc.rule.cover_missing_title", "dimension": "page",
       "name": "封面缺少标题", "status": "executed_passed", "issue_count": 0},
      {"check": "P3", "rule_id": "qc.rule.text_truncated", "dimension": "page",
       "name": "文本超长被截断", "status": "executed_passed", "issue_count": 0}
    ]
  },
  "summary": {
    "issue_count": 21,
    "by_severity": {"critical": 0, "major": 21, "minor": 0},
    "by_dimension": {"page": 14, "lecture": 7},
    "by_check": {"P4": 14, "L1": 7},
    "slide_count": 15,
    "lecture_rows": 9
  }
}
```

### 7.2 `GET /api/qc/{report_id}`

请求：`GET /api/qc/qc_8ca9352988394c95`

响应（HTTP 200，报告头与上面一致，`issues` 共 21 条，此处展示排序后的前 2 条）：

```json
{
  "report_id": "qc_8ca9352988394c95",
  "deck_id": "e98ce7ec0f8a",
  "deck_fingerprint": "sha256:f8a88f7ed2a9edad9b997347e79eada499f9f91fd2239d9875d27fefce7e2a5a",
  "mode": "rule_only",
  "status": "completed",
  "issue_count": 21,
  "duration_ms": 3.411,
  "created_at": "2026-12-11T04:23:51.097585+00:00",
  "rule_version": "2026-12-11.1",
  "coverage": { "...25 个检查点明细 + status_summary..." },
  "summary": { "...同 POST..." },
  "issues": [
    {
      "issue_id": "L1-001",
      "report_id": "qc_8ca9352988394c95",
      "deck_id": "e98ce7ec0f8a",
      "dimension": "lecture",
      "check": "L1",
      "severity": "major",
      "status": "confirmed",
      "source": "rule",
      "page_index": 1,
      "ref": null,
      "ref_present": null,
      "what": "第2页第1段讲稿的 target「title」在该页不存在",
      "evidence": {
        "type": "invalid_target",
        "field": "lectures[1].segments[0].target",
        "actual_value": "title",
        "expected": null,
        "quote": null,
        "limit": null,
        "actual": null,
        "other_page_index": null,
        "allowed_targets": ["scenario", "point-0", "point-1", "point-2", "note"],
        "segment_index": 0,
        "note": "target 不在 allowed_targets 中"
      },
      "why": "页面没有该元素时前端找不到高亮目标，讲到这一段时高亮会凭空消失",
      "suggestion": "把 target 改为该页真实存在的元素，或重新生成该页讲稿；本批只报告不修改",
      "fix_level": "confirm",
      "confidence": 1.0,
      "rule_id": "qc.rule.lecture_invalid_target",
      "rule_version": "2026-12-11.1"
    },
    {
      "issue_id": "P4-001",
      "report_id": "qc_8ca9352988394c95",
      "deck_id": "e98ce7ec0f8a",
      "dimension": "page",
      "check": "P4",
      "severity": "major",
      "status": "confirmed",
      "source": "rule",
      "page_index": 1,
      "ref": "title",
      "ref_present": false,
      "what": "第2页缺少页面标题",
      "evidence": {
        "type": "missing_field",
        "field": "slides[1].title",
        "actual_value": "",
        "expected": "非空页面标题",
        "quote": null,
        "limit": null,
        "actual": null,
        "other_page_index": null,
        "allowed_targets": null,
        "segment_index": null,
        "note": null
      },
      "why": "页面缺少标题会影响教学内容识别和讲解定位",
      "suggestion": "根据本页教学内容补充简洁明确的标题（不超过 20 字）",
      "fix_level": "confirm",
      "confidence": 1.0,
      "rule_id": "qc.rule.missing_slide_title",
      "rule_version": "2026-12-11.1"
    }
  ]
}
```

排序规则：先按严重度（critical → major → minor），再按 `page_index`（None 排最后），
最后按 `issue_id` 字典序。因此同为 major、同为第 2 页时 `L1-001` 排在 `P4-001` 之前。

### 7.3 错误响应（真实输出）

| 场景 | 状态码 | 响应体 |
| --- | --- | --- |
| 课件不存在 | 404 | `{"detail": {"code": "not_found", "message": "课件不存在或已被删除。"}}` |
| 不支持的模式 | 400 | `{"detail": {"code": "unsupported_mode", "message": "当前只支持 rule_only 规则检查模式。"}}` |
| 报告不存在 | 404 | `{"detail": {"code": "not_found", "message": "质检报告不存在。"}}` |

另有两种内部错误：`422 invalid_deck_data`（课件数据无法通过 schema 校验）、
`500 qc_check_failed` / `500 qc_save_failed`（保存失败时课件不受影响）。

**`mode` 不支持时直接返回 400，不做静默降级。** 测试断言该请求不会产生任何 `perf_runs` 记录。

---

## 8. 历史 9 份课件的真实检查结果

运行方式：`python scripts/qc_regression.py`，使用 sqlite **只读 URI**（`file:...?mode=ro`）打开真实数据库，
**不调用 `init_db()`、不写入任何表**。

| deck_id | 标题 | 页数 | 旧规则 | 新引擎 | 讲解行/段 | 非法 target | 问题分布 | 旧耗时 | 新耗时 | 讲解耗时 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 441df7ca51db | 一次函数：从出租车计费说起 | 16 | 0 | 0 | 0/0 | 0 | {} | 0.077ms | 0.163ms | 0.003ms |
| afd69ef4906e | 质量守恒定律（重命名测试） | 15 | 0 | 0 | 0/0 | 0 | {} | 0.061ms | 0.078ms | 0.001ms |
| b8e67fe1d6b9 | 质量守恒定律 | 14 | 0 | 0 | 0/0 | 0 | {} | 0.047ms | 0.061ms | 0.001ms |
| 4baae3dd921b | Python print() 入门 | 16 | 0 | 0 | 3/21 | 0 | {} | 0.057ms | 0.079ms | 0.033ms |
| f61556b00773 | Python 第一课：学会用 print() 说话 | 16 | 0 | 0 | 2/13 | 0 | {} | 0.053ms | 0.076ms | 0.019ms |
| e98ce7ec0f8a | print() 入门：让程序开口说话 | 15 | 14 | 14 | 9/62 | 7 | P4×14, L1×7 | 0.112ms | 0.236ms | 0.136ms |
| 11494eeeef49 | print() 课堂演示（改名测试） | 16 | 15 | 15 | 0/0 | 0 | P4×15 | 0.057ms | 0.189ms | 0.004ms |
| e63355aa4b28 | Python 的第一句话：print() | 15 | 14 | 14 | 2/11 | 1 | P4×14, L1×1 | 0.055ms | 0.183ms | 0.030ms |
| 244ccbd32d23 | 一次函数：从生活变化到直线图象 | 14 | 0 | 0 | 0/0 | 0 | {} | 0.049ms | 0.071ms | 0.001ms |
| **合计** | | **137** | **43** | **43** | **16 行 / 107 段** | **8** | P4×43, L1×8 | | | |

说明：

- "旧规则"与"新引擎"两列只统计**课件规则**（23 条），因此两者可直接比较，9 份全部一致。
- "非法 target"来自新增的 L1 规则，旧引擎没有对应检查，因此不参与一致性比较。
- 接口层面的问题总数 = 课件规则 + 讲解规则 = 43 + 8 = **51 条**（见第 13 章接口回归）。
- 9 份课件中 6 份零问题，3 份有问题；问题全部集中在 **P4（正文页缺少标题）** 与 **L1（讲稿 target 不存在）**。
- 全部 43 条 P4 意味着这 3 份历史课件是早期生成、缺少 `merge_outline_titles` 标题补齐的产物；
  **本批只报告，未做任何修改**。

---

## 9. 27 份基准数据对比结果

数据来源：`backend/bench_results/*.deck.json`，共 **27 个文件**，全部存在。

| 项目 | 结果 |
| --- | --- |
| 文件数 | 27 |
| 旧/新不一致的文件数 | **0** |
| 旧规则问题合计 | 0 |
| 新引擎问题合计 | 0 |

**必须如实说明这组数据的证明力有限：** 27 份基准课件在两个引擎下都是 0 问题，
因为这些文件是生成流程走完 `quality_control` 之后的最终稿，规则问题已被修复。
因此该对比只能证明"新引擎在干净课件上不产生误报"，
**不能证明新引擎的检出能力与旧引擎等价**。检出等价性由第 10 章的构造用例覆盖：
每个检查点都有专门构造的命中用例，并逐条比对旧/新引擎的问题数量。

---

## 10. 新增测试数量及测试结果

| 测试文件 | 测试数 | 覆盖内容 |
| --- | --- | --- |
| `tests/test_qc_structured.py` | 50 | 干净课件基线、rule_version、issue_id 唯一性、无重复问题、25 个检查点逐条命中、旧/新引擎等价性、27 份基准对照、10 个讲解 target 场景、证据模型约束、覆盖率、排序 |
| `tests/test_qc_db.py` | 8 | 新库初始化、旧库升级（原有表结构逐字节不变）、重复初始化、报告与问题往返、未知报告返回 None、重复 issue_id 触发整批回滚、`list_lectures` 只读、保存报告不影响 decks/lectures/perf_runs |
| `tests/test_qc_api.py` | 10 | 干净课件 0 问题、问题课件计数、默认 mode、未知课件 404、不支持 mode 400、Issue 字段完整性、排序、未知报告 404、重复读取幂等、不产生 perf_runs |
| `tests/test_qc_readonly.py` | 4 | 前后快照比对（课件行、讲稿行、perf_runs、course.pptx 与 deck.json 的 sha256、qc 表行数）、重复检查只增 qc 记录、保存失败时不改动任何数据、读取报告不产生副作用 |
| **合计** | **72** | |

执行结果：

```
72 passed, 1 warning in 2.28s
```

（唯一警告是 starlette TestClient 对 anyio 别名的弃用提示，与本批改动无关。）

---

## 11. 原有测试回归结果

改动前的基线：**63 个测试全部通过**（`test_api.py`、`test_builder.py`、`test_content_rules.py`、
`test_generator.py`、`test_jobs_api.py`、`test_llm_config.py`、`test_perf.py`）。

改动后全量执行：

```
135 passed, 1 warning in 9.99s
```

135 = 63（原有）+ 72（新增）。**原有 63 个测试无一处修改、无一处失败、无一条断言被放宽。**

前端回归（本次未改动 `frontend/` 任何文件，仍执行验证）：

| 检查 | 结果 |
| --- | --- |
| `npx tsc --noEmit` | 退出码 0 |
| `npx next build` | 成功，路由 `/`、`/preview`、`/icon.svg` 正常产出 |

---

## 12. 只读安全验证结果

### 12.1 生产数据库未被改动

全部回归与测试执行完毕后，用只读连接检查真实数据库 `backend/data/zhike.db`：

| 项目 | 结果 |
| --- | --- |
| 表清单 | `decks`、`lectures`、`perf_runs`（**无 qc_reports / qc_issues**） |
| decks 行数 | 9 |
| lectures 行数 | 16 |
| perf_runs 行数 | 42 |
| 数据库文件 mtime | 2026-12-10 23:36:43（未变化） |

即：本批的所有验证都没有在生产库上创建表或写入记录。
`qc_reports` / `qc_issues` 只会在下次正常启动后端、执行 `init_db()` 时以 `CREATE TABLE IF NOT EXISTS` 方式创建。

### 12.2 回归脚本的只读实现

`scripts/qc_regression.py` 默认模式使用 `sqlite3.connect("file:<path>?mode=ro", uri=True)`，
不调用 `init_db()`，不执行任何 INSERT/UPDATE/DELETE。
`--api` 模式先把数据库**复制到临时目录**，再把 `db.DB_PATH` 与 `config.DATA_DIR` 指向副本，
用 `TestClient` 跑真实接口，跑完即删除临时目录。全程不触碰生产数据。

### 12.3 自动化只读测试

`tests/test_qc_readonly.py` 的 4 个测试在临时数据库上做前后快照比对，断言：

- 课件行内容、讲稿行内容、`perf_runs` 行数在检查前后完全一致；
- `course.pptx` 与 `deck.json` 的 sha256 在检查前后完全一致；
- 唯一发生变化的是 `qc_reports` / `qc_issues` 的行数；
- 重复执行检查只增加 qc 表记录，不改变其他任何数据；
- `save_qc_report` 抛异常时接口返回 500 `qc_save_failed`，且数据库零改动；
- 读取报告（GET）不产生任何写入。

### 12.4 未执行的高风险动作

本批**未**执行、也未被要求执行：修改课件、重新生成讲稿、删除讲解缓存、自动修复、
调用 LLM、调用 TTS、写入 `perf_runs`、修改环境变量或 Secrets、云端发布。

---

## 13. 性能测试结果

### 13.1 纯函数耗时（9 份历史课件，只读）

| 项目 | 范围 |
| --- | --- |
| 旧 `check_deck` | 0.047 – 0.112 ms |
| 新 `check_deck_structured` | 0.061 – 0.236 ms |
| 新 `check_lecture_targets` | 0.001 – 0.136 ms |

新引擎比旧引擎慢约 1.3–3.3 倍，原因是需要构造结构化对象（pydantic 模型）并计算 `ref_present`。
绝对耗时在 0.3 ms 以内，对生成流程无影响（**本批未接入生成流程**）。

### 13.2 接口耗时（临时数据库副本，9 份课件真实调用）

| deck_id | HTTP | issue_count | 返回条数 | duration_ms |
| --- | --- | --- | --- | --- |
| 441df7ca51db | 200 | 0 | 0 | 4.264 |
| afd69ef4906e | 200 | 0 | 0 | 2.386 |
| b8e67fe1d6b9 | 200 | 0 | 0 | 1.957 |
| 4baae3dd921b | 200 | 0 | 0 | 2.017 |
| f61556b00773 | 200 | 0 | 0 | 2.380 |
| e98ce7ec0f8a | 200 | 21 | 21 | 2.219 |
| 11494eeeef49 | 200 | 15 | 15 | 2.676 |
| e63355aa4b28 | 200 | 15 | 15 | 2.385 |
| 244ccbd32d23 | 200 | 0 | 0 | 1.791 |
| **合计** | 全部 200 | **51** | **51** | **22.075 ms** |

单次检查耗时 1.79–4.26 ms，9 份合计 22.075 ms。
`issue_count` 与 `GET` 返回的条数逐份一致，说明报告落库与读取没有丢条。

**说明**：以上耗时是单次运行结果，不是多次取平均。按项目既有的测量纪律，
如需给出稳定的性能结论，应至少重复多次并报告中位数与最差值；本批未做该级别的测量。

---

## 14. 未实现和未验证事项

### 14.1 明确未实现（任务书已排除，本批也不做）

| 项目 | 状态 |
| --- | --- |
| 六维度 LLM 智能检查 | 未实现 |
| 知识准确性 AI 判断 | 未实现 |
| AI 教学质量评分 / 等级 | 未实现（本报告不输出任何分数或等级） |
| 自动修复与局部修复 | 未实现 |
| 版本管理与回滚 | 未实现 |
| 质检前端面板 | 未实现 |
| 多问题高亮 UI | 未实现 |
| Python 代码执行 / 模拟解释器 / L3 代码沙箱 | 未实现 |
| 页级缓存与 Token 预算控制 | 未实现 |
| 云端 QC 接口、云端数据库修改、线上发布 | 未实现、未执行 |

以上对应 `coverage.unimplemented_dimensions` 中的 4 个维度：
`knowledge_accuracy`、`teaching_method`、`visual_review`、`lecture_semantic_quality`。

### 14.2 本批未验证的事项

| 事项 | 说明 |
| --- | --- |
| 真实 uvicorn 服务启动后的接口表现 | 本批只用 `TestClient` 验证；未启动真实后端进程，因此未验证真实 HTTP 栈、并发与超时行为 |
| 浏览器端 13 项回归 | 未执行。理由：本批无任何前端改动，新增的两个接口前端尚未调用；且本次未启动前后端服务 |
| 生产库上 `init_db()` 的实际升级 | 未在生产库执行。已通过 `test_qc_db.py` 在旧结构数据库副本上验证升级后原有表逐字节不变 |
| 大课件 / 极端数据性能 | 未测。现有样本最大 16 页、107 段讲稿 |
| 并发调用质检接口 | 未测。接口为只读 + 独立写入 qc 表，理论无冲突，但未实测 |
| 多次重复测量的稳定耗时 | 未做，第 13 章为单次运行结果 |

---

## 15. 已知问题和后续建议

### 15.1 已知问题

1. **P6 在 `layout="code"` 上永远不会触发。**
   `schemas.CODE_MAX_LINES = 14` 与 `limits.CODE_LINE_CAPS["code"] = 14` 相同，
   schema 校验已经拦住了超长代码，规则检查拿不到超限数据。只有 `result`(8) 与 `case`(10) 版式可能触发。
   已有两个测试记录该行为。**未修改**（改动会牵动生成链路，超出本批范围）。

2. **P3 在封面页不会执行。**
   旧 `check_deck` 对封面页在截断检查之前就 `continue` 了，新引擎保持一致。
   已有测试 `test_p3_never_runs_on_cover_page` 固化该行为。

3. **3 份历史课件存在 43 条 P4（正文页缺标题）与 8 条 L1（讲稿 target 不存在）。**
   这些是真实存在的历史问题，本批只报告不修复。修复需要产品决策（补标题 vs 重新生成讲稿）。

4. **27 份基准课件全部 0 问题**，导致基准对照的证明力有限（见第 9 章）。

5. **本仓库不是 git 仓库**，无法用 `git diff` 证明改动范围，只能用 mtime 佐证。

6. **未做多次重复性能测量**，第 13 章耗时为单次结果。

### 15.2 后续建议

1. 批次 1 接入六维度 LLM 检查时，应把 L1/L2 的确定性结果作为前置过滤，避免 LLM 重复报告同一问题。
2. 为历史课件的 43 条 P4 与 8 条 L1 单独排一次修复批次，修复前先与产品确认策略。
3. 增加一批"故意写错"的教学内容样本作为检出基准，补足当前基准集全部干净的缺口。
4. 若要让 P6 在 `code` 版式生效，需要先决定是放宽 schema 还是提高渲染上限，属于生成链路改动，应单独评估。
5. 质检接口接入前端前，建议先补一次真实服务启动 + 浏览器端验证。

---

## 16. 是否达到批次 0 验收标准

| 验收项 | 结论 | 证据 |
| --- | --- | --- |
| 23 条确定性规则升级为结构化 Issue | **达到** | 第 4 章映射表；9 份历史课件旧 43 / 新 43 完全一致；27 份基准 0 不一致 |
| 新增讲解 target 合法性检查 | **达到** | 第 5 章；真实命中 8 条非法 target |
| 新增只读质检接口 | **达到** | 第 7 章真实请求/响应；第 13 章 9 份课件全部 HTTP 200 |
| 新增质检报告与问题记录表 | **达到** | 第 6 章 DDL；`test_qc_db.py` 验证旧库升级后原有表不变 |
| 结构化规则引擎自动化测试 | **达到** | 新增 72 个测试全部通过 |
| 历史 9 份课件只读回归 | **达到** | 第 8 章；生产库表清单、行数、mtime 均未变化 |
| 只读安全约束 | **达到** | 第 12 章；4 个只读测试 + 生产库实测 |
| 不影响现有生成与讲解功能 | **达到** | 原有 63 个测试全绿；`qc.py`/`generator.py`/`lecture.py` 等未改动；前端 tsc 与 build 通过 |
| 输出完整开发报告与测试证据 | **达到** | 本文件 |
| 实现检查点数量 | **25 个，非任务书提到的 24 个** | 第 1 章已说明原因，未为凑数合并或注水 |
| 不调用真实 LLM / 不执行 AI 生成代码 / 不发布云端 / 不改 Secrets | **达到** | 全批 `llm_checks = 0`；未触碰 `.env` 与云端 |

**结论：批次 0 的功能验收项全部达到。**

**同时必须明确：本批只实现确定性规则检查，不代表已经实现完整的 AI 教学质量评价系统。**
本报告不包含任何教学质量评分、等级或"通过率"结论；
知识准确性、教学方法、视觉呈现、讲稿语义质量四个维度尚未实现，
任何课件"质检通过"仅表示它没有命中这 25 条结构性与完整性规则，不代表其教学内容正确或教学效果良好。
