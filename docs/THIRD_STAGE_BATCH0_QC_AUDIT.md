# 智课 PPT · 第三阶段第二批 · 批次 0 独立代码审计报告

- 审计日期：2026-12-11
- 审计对象：`backend/app/qc_models.py`、`qc_rules.py`、`db.py`、`main.py`（批次 0 改动）及配套测试
- 审计方式：逐行读代码 + 独立脚本复算 + 真实前端组件 SSR 渲染比对 + 真实 FastAPI 服务运行
- 审计原则：不修改业务代码、不修改数据库、不修改课件、不调用真实 LLM、不发布

> 本报告不以开发报告的结论为依据，所有结论均给出代码位置或实测输出。
> 开发报告中的结论与实测不符之处，在第 10 章逐条列出。

---

## 1. 审计范围

| 审计项 | 是否覆盖 | 方式 |
| --- | --- | --- |
| L2 讲解缓存异常检测 | 已覆盖 | 读代码 + 临时库写入 6 种异常行实测 |
| ref / ref_present 与前端一致性 | 已覆盖 | 真实 `SlideView.tsx` 转译后 SSR 渲染，逐页提取 `data-lecture-ref` 与 `allowed_targets` 比对 |
| 25 个检查点覆盖率统计 | 已覆盖 | 读代码 + 4000 份随机课件差分 + 5 个覆盖率边界场景 |
| 23 条旧规则兼容性 | 已覆盖 | 4000 份随机课件差分（问题数 + 逐页归属），不依赖 27 份干净基准 |
| 数据库与只读安全 | 已覆盖 | 临时副本上实测事务、回滚、幂等、文件哈希 |
| API 真实运行 | 已覆盖 | 临时数据目录启动真实 uvicorn 服务，curl 实测 |
| 前端实际高亮行为 | **未验证** | 只做静态渲染比对，未在浏览器中观察高亮框 |
| 云端 / 线上 | **未验证** | 按要求不执行 |
| 生产库迁移 | **未验证** | 按要求不执行 |

新增文件仅限本报告与临时审计脚本（位于系统临时目录，未进入仓库）。

---

## 2. 实际检查的代码文件

| 文件 | 审计内容 |
| --- | --- |
| [backend/app/qc_rules.py](file:///F:/tz/backend/app/qc_rules.py) | 全部 736 行：25 个检查点判定条件、L1/L2、覆盖率、排序 |
| [backend/app/qc_models.py](file:///F:/tz/backend/app/qc_models.py) | 全部 129 行：Issue / Evidence / 报告模型与校验器 |
| [backend/app/db.py](file:///F:/tz/backend/app/db.py) | `_session`、`init_db`、`list_lectures`、`save_qc_report`、`get_qc_report`、`save_lecture`、`delete_deck` |
| [backend/app/main.py](file:///F:/tz/backend/app/main.py) | 两个 QC 接口（244–302 行）、异常处理、依赖导入 |
| [backend/app/lecture.py](file:///F:/tz/backend/app/lecture.py) | `allowed_targets`（41–84 行）、`generate_lecture`（129–163 行） |
| [backend/app/schemas.py](file:///F:/tz/backend/app/schemas.py) | `SlideCode.clamp_code`、`TEXT_LIMITS`、`Slide` 校验器 |
| [backend/app/limits.py](file:///F:/tz/backend/app/limits.py) | 各版式显示上限 |
| [backend/app/qc.py](file:///F:/tz/backend/app/qc.py) | 旧 23 条规则（未改动，作为兼容性基准） |
| [frontend/components/SlideView.tsx](file:///F:/tz/frontend/components/SlideView.tsx) | 全部 `data-lecture-ref` 渲染条件（只读，未修改） |
| `backend/tests/test_qc_*.py`（4 个） | 断言内容与覆盖路径 |

---

## 3. 25 个检查点的审计结果

独立验证手段：4000 份随机构造课件（14 种版式 × 随机字段/条数/截断/重复）跑新引擎，统计每个检查点的命中次数。

| 检查点 | 能否触发 | 随机样本命中 | 结论 |
| --- | --- | --- | --- |
| P1 封面缺 tagline | 能 | 2017 | 正常 |
| P2 封面缺标题 | 能 | 819 | 正常 |
| P3 文本被截断 | 能 | 8666 | 正常，但**永不在封面页触发**（见下） |
| P4 正文页缺标题 | 能 | 21314 | 正常 |
| P5 要点超上限 | 能 | 6505 | 正常 |
| P6 代码超行数 | **部分** | 1474 | 仅 `case`/`result` 版式可触发，`code` 版式**永不触发**（见下） |
| C1 内容空洞 | 能 | 3063 | 正常 |
| C2 代码页缺逐行解析 | 能 | 1981 | 正常 |
| C3 概念页缺例子 | 能 | 1751 | 正常 |
| C4 答案页缺解析 | 能 | 1902 | 正常 |
| C5 对比页缺对照表 | 能 | 1799 | 正常 |
| C6 流程页缺步骤 | 能 | 1856 | 正常 |
| C7 常见错误页缺内容 | 能 | 1903 | 正常 |
| C8 要点页缺要点 | 能 | 1299 | 正常 |
| C9 解释重复 | 能 | 8999 | 正常 |
| C10 要点重复 | 能 | 55 | 正常 |
| D1 代码缺运行结果 | 能 | 1706 | 正常 |
| S1 缺练习页 | 能 | 1964 | 正常 |
| S2 缺答案页 | 能 | 1927 | 正常 |
| S3 练习后未紧跟答案 | 能 | 2657 | 正常 |
| S4 题数与答案数不一致 | 能 | 32 | 正常 |
| S5 末页不是总结 | 能 | 3709 | 正常 |
| S6 缺概念或实例页 | 能 | 466 | 正常 |
| L1 讲解 target 不存在 | 能 | 真实数据 8 条 | 正常，但存在**系统性漏报**（第 5 章） |
| L2 讲解缓存不可用 | **部分** | 真实路径 6 条 | 5 个子条件中 1 个**在真实查询路径下不可达**（第 4 章） |

### 3.1 P6 在 `code` 版式无法触发——判定为设计限制，不是实现缺陷

实测（原始 20 行代码的 `code` 页）：

```
原始行数 20 -> 校验后行数: 14
CODE_MAX_LINES = 14 | CODE_LINE_CAPS = {'code': 14, 'result': 8, 'case': 10}
P6 是否触发: False
```

原因：[schemas.py:22-27](file:///F:/tz/backend/app/schemas.py#L22-L27) 的 `clamp_code` 在 `Slide` 校验阶段就把代码裁剪到 `CODE_MAX_LINES = 14`，
而 [limits.py:30](file:///F:/tz/backend/app/limits.py#L30) 的 `CODE_LINE_CAPS["code"]` 也是 14。
[qc_rules.py:337-350](file:///F:/tz/backend/app/qc_rules.py#L337-L350) 拿到的永远是已裁剪的数据，条件 `lines > 14` 恒为假。

随机样本中 P6 的版式分布为 `{'case': 690, 'result': 784}`，`code` 为 0，与上述分析一致。

**判定**：这是**设计限制**，不是批次 0 的实现缺陷（旧引擎 `qc.check_deck` 有完全相同的盲区，兼容性未受影响）。
但它有一个真实后果：`code` 页超长代码被**静默裁剪**，前后端都只看到 14 行，质检却报"通过"。
即"代码超长被静默截断"这一类问题在 `code` 版式上**没有任何质检信号**。

### 3.2 P3 永不在封面页触发

[qc_rules.py:159-182](file:///F:/tz/backend/app/qc_rules.py#L159-L182) 对封面页在截断检查之前 `continue`，
与旧引擎 [qc.py:42-47](file:///F:/tz/backend/app/qc.py#L42-L47) 行为一致。
随机样本中 P3 的版式分布不含 `cover`，命中的字段只有 `tagline` / `en_title` / `subtitle`（均来自非封面页）。

**判定**：与旧引擎一致，属既有行为，不是批次 0 引入的差异。
副作用：[qc_rules.py:71-78](file:///F:/tz/backend/app/qc_rules.py#L71-L78) 的 `FIELD_REFS` 中 `tagline`/`subtitle` 两项
只在非封面页被用到，而那里 `allowed_targets` 永不包含它们，因此这两项的 `ref_present` 恒为 `False`（无害，但语义上是死配置）。

---

## 4. L2 检测路径分析

### 4.1 真实 SQL

[db.py:240-256](file:///F:/tz/backend/app/db.py#L240-L256)：

```python
rows = conn.execute(
    "SELECT deck_id, slide_index, segments_json, created_at FROM lectures "
    "WHERE deck_id=? ORDER BY slide_index",
    (deck_id,),
).fetchall()
```

**查询已经按 `deck_id` 过滤**，因此 `deck_id` 不匹配的记录不会进入 `check_lecture_targets`。

### 4.2 实测：6 种异常行在两条路径下的表现

在临时数据库副本中写入 6 种异常讲解行（目标课件 `4baae3dd921b`，16 页）：

| 异常类型 | `db.list_lectures` 是否取回 | 真实路径 L2 | 内存构造 L2 |
| --- | --- | --- | --- |
| A `deck_id` 不匹配 | **未取回** | **未报出** | 报出（major） |
| B 页面索引越界（999） | 取回 | 报出（major） | 报出 |
| C `segments_json` 无法解析 | 取回 | 报出（major） | 报出 |
| D 解析结果不是数组 | 取回 | 报出（major） | 报出 |
| E 空数组 | 取回 | 报出（**minor**） | 报出（minor） |
| F 段落不是对象 | 取回 | 报出 2 条（major） | 报出 2 条 |

实测输出（真实路径）：

```
取回： [0, 2, 3, 4, 5, 13, 15, 999]
A deck_id 不匹配: 未取回
L2 条数： 6
```

内存构造路径（绕过 SQL 过滤）：

```
L2 page_index=0 severity=major what=讲解缓存的 deck_id 与当前课件不一致（缓存属于 other-deck-xyz）
L2 条数： 7
```

### 4.3 结论

1. **内存构造数据测试通过**：`test_qc_structured.py:456-460` 用 `deck_id="other_deck"` 构造行，能报出 L2。
2. **实际数据库查询路径无法触发 `deck_id` 不匹配这一分支**。这是**检测覆盖缺陷**：
   开发报告第 5.3 节声称 L2 能发现"缓存属于其他课件"，该结论只在内存构造数据下成立，
   经由 `POST /api/decks/{id}/qc` 的真实链路**永远不会产生这条问题**。
3. 其余 4 类（越界 / 无法解析 / 非数组 / 空数组 / 段落非对象）在真实查询路径下**可以触发**，判定条件与严重度（含空数组降级为 `minor`）均正确。
4. 补充事实：应用自身的写入路径也不会产生这些行——
   [main.py:309-310](file:///F:/tz/backend/app/main.py#L309-L310) 拒绝越界页码，
   [lecture.py:142-163](file:///F:/tz/backend/app/lecture.py#L142-L163) 只产出非空 dict 列表，
   [db.py:232-237](file:///F:/tz/backend/app/db.py#L232-L237) 用 `json.dumps` 落库。
   因此 L2 实际只能发现"由其他途径写入的脏数据"，属于防御性检查，而非当前链路的可达缺陷。

---

## 5. ref / ref_present 一致性分析

### 5.1 验证方法

不依赖人工阅读 JSX：用 `sucrase` 转译真实的 [SlideView.tsx](file:///F:/tz/frontend/components/SlideView.tsx)（副本，追加导出，未改动原文件），
用 `react-dom/server` 渲染 `SlideInner`，正则提取真实存在的 `data-lecture-ref`，再与后端 `allowed_targets` 逐例比对。

- 构造用例 51 个（覆盖 14 种版式 × 全字段/最小/边界形态）
- 真实页面 519 页（9 份历史课件 137 页 + 27 份基准课件 382 页）

### 5.2 构造用例比对结果

| 方向 | 用例数 | 含义 |
| --- | --- | --- |
| 后端多报（`allowed_targets` 有、DOM 没有） | 22 | L1 会**漏报**；`ref_present` 会给出**错误的 True** |
| 后端少报（DOM 有、`allowed_targets` 没有） | 8 | L1 会**误报** |

典型多报：

| 用例 | 多报的 ref | 根因（前端代码位置） |
| --- | --- | --- |
| `full::cover` | `subtitle` | [SlideView.tsx:177-185](file:///F:/tz/frontend/components/SlideView.tsx#L177-L185)：`tagline \|\| subtitle` 只渲染一个元素，ref 取 `tagline ? "tagline" : "subtitle"`，两者同时存在时 DOM 只有 `tagline` |
| `full::intro` / `objectives` / `bullets` / `summary` 等 | `scenario` / `example` / `explanation` / `note` / `code` / `output` | `allowed_targets` 不看版式一律追加，前端按版式决定是否渲染 |
| `case::code_and_example` / `case::scenario_and_example` | `example` | [SlideView.tsx:436](file:///F:/tz/frontend/components/SlideView.tsx#L436)：`slide.example && !slide.code` 才渲染 |

典型少报：

| 用例 | 少报的 ref | 根因 |
| --- | --- | --- |
| `cover::empty_title_decktitle` 等 3 例 | `title` | [SlideView.tsx:171-176](file:///F:/tz/frontend/components/SlideView.tsx#L171-L176) 封面标题**无条件渲染**（内容回退到 `deckTitle`），而 `allowed_targets` 用 `slide.title.strip()` 判断 |
| `code::no_steps_5_points` | `point-3`、`point-4` | [SlideView.tsx:376](file:///F:/tz/frontend/components/SlideView.tsx#L376) 渲染 `items.slice(0, 6)`，而 `POINT_CAPS["code"] = 3` |
| `compare/flow/mistakes/answer::empty_with_points` | `point-0..2` | 这些版式内容为空时前端 `break` 回退到默认要点渲染（[SlideView.tsx:476](file:///F:/tz/frontend/components/SlideView.tsx#L476)、[514](file:///F:/tz/frontend/components/SlideView.tsx#L514)、[552](file:///F:/tz/frontend/components/SlideView.tsx#L552)、[583](file:///F:/tz/frontend/components/SlideView.tsx#L583)），而 `allowed_targets` 对这些版式返回 0 个 point ref |

### 5.3 真实 519 页比对结果

```
总页数：519
后端多报：102 页   （note 66、example 33、explanation 7、scenario 5）
后端少报：0 页
```

真实数据中**没有**少报，因此当前 8 条 L1 不会因此误报；但多报影响 19.7% 的页面。

### 5.4 对真实讲稿的实际影响（关键结论）

对 9 份历史课件的 107 段讲稿逐段核对"target 是否真实存在于 DOM"：

```
讲稿总段数：107
target 在 DOM 上不存在的段数：10
引擎 L1 报出条数：8      -> 全部为真阳性（逐条核对 DOM 均不存在）
引擎 L1 漏报条数：2      -> target 均为 note
```

漏报的两段：

| 课件 | 页 | 段 | target | 后端 allowed_targets | 引擎 |
| --- | --- | --- | --- | --- | --- |
| `4baae3dd921b` | 第 16 页（summary） | 第 8 段 | `note` | 有 | 未报 |
| `e98ce7ec0f8a` | 第 15 页（summary） | 第 7 段 | `note` | 有 | 未报 |

**L1 在真实数据上的召回率为 8/10 = 80%。**

### 5.5 漏报不是历史遗留，当前生成流程仍会继续产生

用假的 `chat_json`（不调用真实 LLM）跑当前 `generate_lecture`，输入一个带 `note` 的 summary 页：

```
DOM refs: ['point-0', 'point-1', 'title']
allowed_targets: ['title', 'point-0', 'point-1', 'note']
生成 target: ['point-0', 'point-1', 'title', 'title', 'title', 'note', 'title']
DOM 不存在: ['note']
```

[lecture.py:154-162](file:///F:/tz/backend/app/lecture.py#L154-L162) 的"补漏"逻辑会为每一个未被覆盖的 ref 追加一段讲稿，
而 `note` 在 summary 版式上根本不存在，因此**当前代码会持续产出这类无效 target**，L1 又检测不到。

### 5.6 结论

1. **缺少标题时 `ref_present=false` 标记正确**：P4 的 `ref` 为 `title`，`allowed_targets` 在标题为空时不返回 `title`，实测 `ref_present=false`。
2. **页面实际存在的元素标记正确**：真实数据 0 页少报。
3. **非页面级问题没有错误生成可高亮 ref**：S1/S2/S6 的 `page_index`、`ref`、`ref_present` 均为 `None`；
   L1 的 `ref`/`ref_present` 均为 `None`（问题本身就是"目标不存在"）。
4. **但 `ref_present=true` 不等于元素真实存在**：由于 `allowed_targets` 多报，102 页真实页面上的 `note`/`example`/`explanation`/`scenario`
   会被判定为"存在"而实际不在 DOM 上。**前端未来不能仅凭 `ref_present` 安全决定是否高亮**。
5. 根因在 [lecture.py:41-84](file:///F:/tz/backend/app/lecture.py#L41-L84)（批次 0 未修改该文件），
   但批次 0 把它当作 `ref_present` 的唯一真值来源，并据此判定 L1，因此**报告第 5.1 节"与前端 SlideView 的渲染逻辑同源"的说法与事实不符**。

---

## 6. 覆盖率统计分析

### 6.1 计数逻辑

[qc_rules.py:666-709](file:///F:/tz/backend/app/qc_rules.py#L666-L709)：对每个检查点，
`lecture` 维度且无讲解行 → `not_applicable`；有问题 → `executed_with_issues`；否则 → `executed_passed`。

### 6.2 实测：存在"空转通过"

| 场景 | 实际检查了什么 | 报告状态 |
| --- | --- | --- |
| 课件没有封面页 | P1/P2 没有任何页面可检查 | `executed_passed` |
| 课件只有封面页 | P3/P4/C2 等没有任何页面可检查 | `executed_passed` |
| 讲解行全部越界不可用 | L1 检查了 **0 段**讲稿 | `executed_passed` |
| 课件 0 页 | 23 条规则一条都没跑 | `executed_passed` 23 条 |

实测输出：

```
场景 1：课件没有封面页
  P1: executed_passed  P2: executed_passed   （该课件是否含 cover 页：False）
场景 3：讲解行全部不可用
  L1: executed_passed  L2: executed_with_issues
  L1 实际检查的讲稿段数: 0
场景 5：空课件（0 页）
  issue 数: 0   executed_passed 数: 23
```

### 6.3 结论

1. `executed_passed` 与 `executed_with_issues` 的计数本身没有算错，但**"规则跑了但没有任何适用对象"被计为通过**，
   与"不能把未检查的项目算作通过"的要求冲突。
2. `not_implemented` 计数的是**维度数（4）**，而 `executed_passed` 计数的是**检查点数（25）**，两者单位不同却放在同一个 `status_summary` 里，
   容易被误读为"25 个检查点里有 4 个未实现"。
3. `unverified` 在 [qc_rules.py:707](file:///F:/tz/backend/app/qc_rules.py#L707) 是**硬编码 0**，不是实测结果，永远不会非零。
4. `not_applicable` 只按"有没有讲解行"判断，不区分"讲解行存在但全部不可用"的情况。
5. 不同课件能得到各自准确的覆盖状态（真实接口验证：干净课件 25 通过 / 0 问题 / 0 不适用）。

---

## 7. 新旧规则兼容性分析

### 7.1 独立差分测试（不依赖 27 份干净基准）

随机构造 4000 份课件（6–14 页，14 种版式随机，字段/条数/截断/重复随机），同时跑旧 `qc.check_deck` 与新 `qc_rules.check_deck_structured`：

```
随机课件数：4000
问题总数不一致：0
页归属不一致：3709
```

页归属差异**全部来自 S5**：旧引擎文案"最后一页不是课程总结（summary）"不含页码，新引擎给 S5 设置了 `page_index = 末页`。
把 S5 按整份级处理后重新比对：

```
把 S5 归为整份级后，页归属仍不一致的样本数： 0 / 4000
```

**结论：4000 份随机课件上，新引擎的问题数量与逐页归属与旧引擎完全一致（S5 的页码是新增信息，不是差异）。**

### 7.2 真实数据独立复算

| 数据 | 旧引擎 | 新引擎 | L1 |
| --- | --- | --- | --- |
| 9 份历史课件 | 43 | 43 | 8 |
| 27 份基准课件 | 0 | 0 | — |

与开发报告一致。基准课件全部为 0 问题（生成流程走完质检后的最终稿），
因此该组数据只能证明"新引擎不产生误报"，检出等价性由 7.1 的随机差分证明——这一点开发报告的表述是准确的。

### 7.3 逐条规则触发条件核对

逐一比对 [qc.py:36-112](file:///F:/tz/backend/app/qc.py#L36-L112) 与 [qc_rules.py:141-460](file:///F:/tz/backend/app/qc_rules.py#L141-L460)：

- 封面 `continue` 位置一致（P1/P2 之后、其余检查之前）
- `_substance(s) < 2` 判定一致，且复用同一个 `_substance` 函数
- 标题空判断 `not s.title.strip()` 一致
- 代码 output、steps<3、example、solutions、compare.rows、flow、mistakes、points 判定一致
- `TEXT_LIMITS` 截断循环一致（同一份 `TEXT_LIMITS` 与 `TRUNCATED` 常量）
- `POINT_CAPS` / `CODE_LINE_CAPS` 上限一致
- `seen_exp` / `seen_points` 去重逻辑一致（含 `len(s.points) >= 2` 的前置条件）
- 整份级 S1/S2/S3/S4/S5/S6 判定一致

未发现判定条件差异。随机差分的 0 不一致是这一点的量化证据。

---

## 8. 数据库安全分析

全部在临时副本上实测（生产库未连接）：

| 检查项 | 结果 | 证据 |
| --- | --- | --- |
| 新增两张表结构与设计一致 | 是 | 与 [db.py:84-122](file:///F:/tz/backend/app/db.py#L84-L122) DDL 一致；`UNIQUE(report_id, issue_id)` 与三个索引存在 |
| 重复初始化是否安全 | 是 | 连续三次 `init_db()` 后五张表数据逐行一致 |
| 事务是否完整 | 是 | 报告与问题在同一 `_session()` 内写入 |
| 保存失败是否留半份报告 | **否** | 写入重复 `issue_id` 触发 `IntegrityError`，`qc_reports` 与 `qc_issues` 均**新增 0 行** |
| 报告已存在时重复保存 | 抛 `IntegrityError`，数据不变 | 1 行报告 / 1 行问题 |
| GET 是否真正只读 | 是 | `get_qc_report` 前后数据库文件 **sha256 未变化** |
| 未知 report_id | 返回 `None`，接口转 404 | 实测 |
| QC 是否污染 `perf_runs` | 否 | 保存 QC 前后 `perf_runs` 均为 42 行 |
| 课件内容是否可能被修改 | 否 | `decks`/`lectures` 行数据保存前后逐行一致；`course.pptx` / `deck.json` 未被触碰 |
| 生产库是否被触碰 | 否 | 仍只有 `decks`/`lectures`/`perf_runs` 三表，9/16/42 行，mtime 仍为 2026-12-10 23:36:43 |

补充观察：

- [db.py:21-34](file:///F:/tz/backend/app/db.py#L21-L34) 的 `_session()` 对读操作也会 `commit()`；实测文件哈希不变，说明只读事务不产生写入。
  但 `sqlite3.connect(DB_PATH)` 在库文件不存在时会创建空文件——正常启动时 `lifespan` 已先 `init_db()`，不构成问题。
- `_session()` 使用全局锁，读写全部串行；真实服务并发测试未见锁超时（见第 9 章）。

---

## 9. API 真实运行结果

用临时数据目录（复制生产库与课件目录）启动**真实 uvicorn 服务**，端口 8731，全程不连接生产数据库。

| 场景 | 结果 |
| --- | --- |
| 服务启动 | 成功，`/api/health` 返回 `{"status":"ok",...}` |
| `POST /api/decks/4baae3dd921b/qc` | HTTP 200，`issue_count=0`，`duration_ms=2.419`，`implemented_checks=25`，`llm_checks=0`，`rule_version=2026-12-11.1` |
| `GET /api/qc/{report_id}` | HTTP 200，返回 0 条问题、25 个检查点明细 |
| 不存在的 deck_id | HTTP 404 `{"code":"not_found","message":"课件不存在或已被删除。"}` |
| 不存在的 report_id | HTTP 404 `{"code":"not_found","message":"质检报告不存在。"}` |
| 不支持的 mode（`full`） | HTTP 400 `{"code":"unsupported_mode",...}` |
| 不传 mode（默认 `rule_only`） | HTTP 200 |
| 大写 `RULE_ONLY` | HTTP 400（mode 区分大小写，未做静默降级） |
| 20 并发 GET 同一报告 | 20/20 HTTP 200，`issue_count` 完全一致 |
| 10 并发 POST 同一课件 | 10/10 HTTP 200，`report_id` 互不相同，`issue_count` 均为 21（P4×14 + L1×7），`duration_ms` 2.52–4.676 |
| `ref_present` 类型 | 经数据库往返后仍为 JSON 布尔 `false` / `null`，未退化为整数 |
| 服务关闭 | 正常停止，端口释放 |

运行后临时库状态：`decks 9 / lectures 16 / perf_runs 42`（均未变），新增 `qc_reports 13 / qc_issues 210`。
生产库复查：仍只有三张表，9/16/42 行，mtime 未变。

**未验证**：长时间压测、>20 并发、真实 HTTP 客户端超时行为、慢查询。

---

## 10. 发现的问题及严重程度

### 高

**H1. `allowed_targets` 与前端真实渲染不一致，导致 L1 系统性漏报、`ref_present` 不可安全依赖**

- 证据：构造用例 22 例多报 / 8 例少报；真实 519 页中 102 页多报；真实 107 段讲稿中 10 段 target 在 DOM 上不存在，引擎只报出 8 段。
- 影响：L1 真实召回率 80%；`ref_present=true` 可能是错的；当前 `generate_lecture` 仍会持续产出无效 target（已实测）。
- 根因：[lecture.py:41-84](file:///F:/tz/backend/app/lecture.py#L41-L84) 不看版式一律追加 `scenario`/`example`/`explanation`/`note`/`code`/`output`，
  且封面标题用 `slide.title` 判断而前端用 `slide.title || deckTitle`。
- 与开发报告的冲突：报告第 5.1 节称 `allowed_targets` "与前端 SlideView 的渲染逻辑同源"，实测不成立。

### 中

**M1. L2 的 `deck_id` 不匹配分支在真实数据库查询路径下不可达**

- 证据：`WHERE deck_id=?` 过滤后该行不会被取回；内存构造路径可报出，真实路径 0 条。
- 影响：开发报告第 5.3 节的能力描述与实际不符；现有测试只覆盖内存路径，无法发现该问题。
- 其余 4 类 L2 子条件在真实路径可触发，判定与严重度正确。

**M2. 覆盖率把"没有任何适用对象"计为 `executed_passed`**

- 证据：无封面页时 P1/P2 通过；讲解行全部不可用时 L1 通过（检查 0 段）；空课件 23 条全部通过。
- 影响：违反"不能把未检查的项目算作通过"。

**M3. `status_summary` 单位混用、`unverified` 硬编码为 0**

- 证据：[qc_rules.py:704-708](file:///F:/tz/backend/app/qc_rules.py#L704-L708)。
- 影响：读者可能误以为 25 个检查点中有 4 个未实现；`unverified` 不是实测值。

### 低

**L1. `code` 版式超长代码被静默裁剪，P6 无任何质检信号**

- 证据：20 行输入被 `clamp_code` 裁到 14 行，P6 不触发。
- 判定：设计限制（旧引擎同样如此），但意味着该类内容丢失不可检出。

**L2. 接口把内部异常文本直接回给客户端**

- 证据：[main.py:270-272](file:///F:/tz/backend/app/main.py#L270-L272) `f"质检执行失败：{e}"`。
- 影响：可能暴露内部实现细节（不含密钥）。

**L3. 覆盖率与摘要使用 `Dict[str, Any]`，契约不受模型约束**

- 证据：[qc_models.py:123-124](file:///F:/tz/backend/app/qc_models.py#L123-L124)。

**L4. `FIELD_REFS` 中 `tagline`/`subtitle` 为死配置**

- 证据：P3 永不在封面触发，而这两项只在封面存在。

**L5. `IssueStatus` 定义了 4 种取值但批次 0 只会产出 `confirmed`**

- 证据：[qc_models.py:17](file:///F:/tz/backend/app/qc_models.py#L17) 与 `_Builder.add` 的 `status="confirmed"`。

---

## 11. 是否需要修复

| 编号 | 是否需要修复 | 建议 | 是否属于批次 0 范围 |
| --- | --- | --- | --- |
| H1 | **需要** | 修正 `allowed_targets` 使其按版式与前端渲染条件一致；在此之前 L1 只能作为"部分覆盖"使用，`ref_present` 不得作为前端高亮的唯一依据 | 根因在 `lecture.py`（批次 0 明确不修改），但批次 0 继承了它，需在验收结论中标注 |
| M1 | **需要** | 要么删除不可达分支并修正报告，要么改为不按 `deck_id` 过滤的查询（后者会扩大读取范围，需授权） | 属于批次 0 |
| M2 | **需要** | 增加"无适用对象"状态（如 `not_applicable`），不计入通过 | 属于批次 0 |
| M3 | **建议** | 统一单位或拆成两个字段；`unverified` 改为实测值 | 属于批次 0 |
| L1 | 建议 | 记录为已知限制；如需检出，应在裁剪前检查 | 超出批次 0（涉及 schema/生成链路） |
| L2 | 建议 | 改为通用错误文案，详细异常只写日志 | 属于批次 0 |
| L3–L5 | 可选 | 视后续批次需要 | 属于批次 0 |

**本次审计未修改任何业务代码、数据库、课件或讲解缓存。**

---

## 12. 批次 0 是否可以最终验收

### 已核实成立的部分

1. 结构化规则引擎真实存在，25 个检查点全部实现，判定条件与旧引擎逐条对齐。
2. **4000 份随机课件差分：问题数量 0 不一致，页归属在归一化 S5 后 0 不一致**；真实 9 份 43/43、基准 27 份 0/0，独立复算一致。
3. 只读安全约束成立：事务完整、失败无半份报告、GET 不写库、`perf_runs` 未被污染、课件与讲稿未被修改、生产库未被触碰。
4. 两个接口在真实 uvicorn 服务上全部按文档工作，错误码与并发行为正常。
5. 原有 63 个测试未被修改（mtime 仍为 12-10），全量 135 个测试通过。

### 与开发报告不符的部分

1. 报告称 L2 能发现 `deck_id` 不匹配的缓存——真实查询路径下不可达。
2. 报告称 `allowed_targets` 与前端渲染同源、`ref_present` 可让前端安全判断高亮——实测 102/519 页不一致，L1 真实召回率 80%。
3. 报告的覆盖率口径未覆盖"空转通过"，与"不能把未检查的项目算作通过"的要求存在偏差。

### 验收结论

**建议：有条件验收。**

批次 0 的**工程交付**（结构化 Issue、只读接口、数据表、测试、只读安全、生成链路零影响）真实、完整、可验证，可以验收。

但**不能**按开发报告的表述验收为"讲解 target 合法性检查已完成"：
L1 存在系统性漏报（H1），L2 有一个不可达分支（M1），覆盖率统计存在空转通过（M2）。
这三条必须在验收记录中写明，并作为下一批次的待办项；在 H1 修复前，
L1 只能被描述为"能发现 target 不在 `allowed_targets` 中的讲稿"，不能描述为"能发现讲稿指向不存在元素"。

**本审计同样不改变批次 0 的性质：它只实现确定性规则检查，不代表已经实现完整的 AI 教学质量评价系统。**

### 未验证事项

- 前端实际高亮行为（仅做静态渲染比对，未在浏览器中观察高亮框）
- 云端与线上环境（按要求未执行）
- 生产库上的 `init_db()` 升级（按要求未执行）
- 长时间 / 高并发压测（仅验证 20 并发 GET、10 并发 POST）
- 8 条真实 L1 问题的历史成因（仓库非 git，无法追溯 `lecture.py` 在讲稿生成时是否已有 target 清洗逻辑；
  只能确认 `lecture.py` 的 mtime 晚于这些讲稿的创建时间）
