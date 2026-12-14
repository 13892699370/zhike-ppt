# 智课 PPT · 第三阶段第二批 · 批次 0.1 技术限制记录

本文件记录批次 0.1 修复后仍然存在、且**本批范围明确不允许修改**的技术限制。
每条都写明：现状、为什么现在不能改、影响范围、未来建议。

---

## 1. P6「代码行数超过版式上限」在 code 版式上无法验证

### 现状

`backend/app/qc_rules.py` 的 P6 判定逻辑：

- `lines > CODE_LINE_CAPS[layout]` → 报告 P6 问题（`result` 上限 8 行、`case` 上限 10 行仍可正常检出）。
- `lines >= CODE_MAX_LINES` 且未超过版式上限 → 记为 `unverified`，并在报告中写明原因。

`CODE_MAX_LINES = 14`（`backend/app/schemas.py`），而 `CODE_LINE_CAPS["code"] = 14`（`backend/app/limits.py`）。
`SlideCode.clamp_code` 在**校验阶段**就把代码裁剪到 14 行，原始行数在进入质检前已经丢失。
因此 code 版式上「刚好 14 行」既可能是合规代码，也可能是被裁剪的结果，规则无法区分。

当前处理方式是如实标记 `unverified`，不计入 `executed_passed`，也不伪造通过。

### 为什么本批不改

任务书 8.1 明确要求：不修改 `SlideCode.clamp_code`、不改变代码行数上限、不改变 PPT 页面布局、不修改历史课件。
放宽裁剪或改变上限都会影响生成链路与历史课件，属于超范围修改。

### 影响范围

- 只影响 `layout == "code"` 的页面。
- `result`（8 行）与 `case`（10 行）版式的代码超长仍可被 P6 检出。
- 被裁剪的历史课件不会被本规则误报，也不会被静默放过，而是显示为 `unverified` 并附带原因。

### 未来设计建议：裁剪前检测

问题的根因是「裁剪发生在校验阶段，质检看到的是裁剪后的数据」。建议在后续批次中把检测点前移到裁剪之前：

1. 在生成链路写入前保留一份未裁剪的原始代码行数（例如生成结果对象上的 `raw_line_count` 字段），质检读取该字段而不是裁剪后的内容。
2. 或者在 `SlideCode` 上增加 `original_line_count: Optional[int]`，由裁剪逻辑在截断时写入，质检据此判断是否超长。
3. 两种方案都需要新增字段，属于 schema 变更，必须先说明旧数据兼容方案（历史课件该字段为 `None` 时保持 `unverified`）与迁移/回滚方案，经确认后再实施。

---

## 2. 云端 Edge Function `frontend/functions/lecture.ts` 仍存在同类缺陷

### 现状

本地后端 `backend/app/lecture.py` 的 `allowed_targets` 已改为严格镜像 `frontend/components/SlideView.tsx` 的真实渲染，
并在 `generate_lecture` 中把无效 target **丢弃并记录告警**（不再静默改写）。

云端函数 `frontend/functions/lecture.ts` 未做同步修改，仍是批次 0 之前的逻辑：

- `allowedTargets`（第 43 行起）按 `limits` 的显示上限推导，并且无条件追加 `scenario` / `example` / `explanation` / `note`，封面同时追加 `tagline` 与 `subtitle`。
  这些 ref 有相当一部分在真实页面上并不存在，属于「后端多报」。
- 第 220 行：`clean.push({ text: ..., target: allowed.has(target) ? target : defaultTarget })`，
  即**把无效 target 静默改写成默认 target**，与任务书 3.3.D「不得静默把一个无效 target 改成其他 target」相违背。

### 为什么本批不改

任务书第十二章明确禁止修改云端 Edge Functions、禁止云端部署。本批只在本地仓库内修复，未触碰该文件（mtime 仍为 2026-12-10）。

### 影响范围

- 若线上讲稿由该云端函数生成，则「讲解 target 与前端真实元素一致」这一保证在云端链路上**不成立**：
  可能生成指向不存在元素的讲稿，或把无效 target 悄悄改成别的元素（高亮与讲稿内容不对应）。
- 本地后端链路（`/api/decks/{id}/lecture`）不受影响。
- 质检接口读取的是数据库里已有的讲解缓存，因此**历史缓存中的无效 target 仍会被 L1 检出**；问题在于云端新生成的讲稿可能继续产生无效 target。

### 建议

另开批次处理云端函数：把 `allowedTargets` 与本地 `lecture.py` 的实现逐条对齐（可直接以本批的 SSR 对照用例作为验收标准），
并把静默改写改为丢弃 + 记录。修改前需要确认线上是否仍在使用该函数生成讲稿。

---

## 3. 并发请求耗时会受 `db._session()` 全局锁影响

### 实测数据（临时环境，11 页课件）

| 场景 | 耗时 |
| --- | --- |
| 规则引擎单线程 | 0.121 ms（0.094–0.275） |
| 规则引擎 10 线程并发（不碰数据库） | 0.16 ms（0.104–0.218） |
| 规则引擎 + 讲解缓存 SQL，10 线程并发 | 11.35 ms（3.019–19.408） |
| 接口 `duration_ms`，10 并发 POST | 首轮均值 35.999 ms，稳态均值 37.765 ms（最小 3.385 ms） |
| 接口 `duration_ms`，单请求 | 2.947 ms / 3.207 ms |

### 归因

`backend/app/db.py` 的 `_session()` 用一把进程级 `threading.Lock` 串行化**所有**连接（读与写）。
接口计时区间包含 `db.list_lectures`，并发时该读取必须排队等待其他请求的写入，耗时因此上升。
规则引擎本身在 10 线程下几乎没有膨胀（0.16 ms）。

### 为什么本批不改

`db.py` 不在本批修改范围，且任务书禁止修改无关业务接口与数据库字段。改动连接模型会影响全部接口，风险远超本批收益。

### 建议

后续如需优化并发，可单独评估：读路径改用只读连接池或缩短锁持有范围（把 `commit()` 与 `close()` 移出锁），
并配套压测，确认不影响写入一致性与 WAL 行为。

---

## 4. 规则引擎的覆盖边界

- 已实现：25 个检查点 / 5 个维度（确定性规则）。
- 未实现：`knowledge_accuracy`、`teaching_method`、`visual_review`、`lecture_semantic_quality` 4 个维度，
  在 coverage 中显式标记为 `not_implemented`，不计入通过数。
- 规则检查**不等于** AI 教学质量评估：内容是否讲对、讲得是否适合学生，仍需人工或后续 LLM 维度判断。

---

## 5. SSR 对照的验证边界

批次 0.1 的前端对照使用 `react-dom/server` 渲染 `SlideView.tsx`，验证的是 `data-lecture-ref` 的**存在性与唯一性**，
不验证文字是否溢出容器、字号是否过小、配色是否可读等视觉问题。视觉溢出仍需人工检查或截图渲染验证。

---

## 6. 生产数据库状态

- 生产库 `backend/data/zhike.db` 在本批全程未被写入（主库文件 mtime 保持 2026-12-10T23:36:43，479232 字节；`zhike.db-wal` 为 0 字节；`PRAGMA integrity_check` = ok；decks 9 / lectures 16 / perf_runs 42 未变）。
- 只读复核用 `file:...?mode=ro` 打开生产库。SQLite 在 WAL 模式下，只读连接同样会读写共享内存索引 `zhike.db-shm`（读锁），
  因此该文件 mtime 会随每次只读连接更新。这不是数据写入，但如需完全零副作用的只读复核，应在后续批次改用数据库副本或 `immutable=1` 连接。

- 生产库当前**没有** `qc_reports` / `qc_issues` 表。这两张表由 `db.init_db()` 中的 `CREATE TABLE IF NOT EXISTS` 在服务启动时自动创建，
  属于正常初始化，**不需要也不应执行生产迁移**；本批未对生产库执行任何迁移。
