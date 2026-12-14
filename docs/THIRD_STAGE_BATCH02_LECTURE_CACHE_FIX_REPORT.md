# 智课 PPT · 第三阶段第二批 · 批次 0.3
# AI 老师讲稿缓存版本兼容与空讲稿状态修复 · 技术报告

- 报告生成时间：2026-12-13（本地时间）
- 适用范围：云端 Edge Function（`frontend/functions/*`）与前端讲稿状态（`frontend/lib/*`、`frontend/components/LecturePanel.tsx`）
- 本次**未发布**任何云端代码、未发布前端站点、未修改线上 Secrets、未连接线上数据库、未执行任何 DDL、未调用真实 LLM

---

## 1. 修改前问题

第一阶段只读审查（10 项）确认的缺陷，全部来自真实代码路径，未做任何推测：

| 编号 | 问题 | 证据位置 | 后果 |
| --- | --- | --- | --- |
| P1 | 讲稿缓存没有版本标记，客户端与服务端都按「裸数组」读写 | `routes.ts` 旧实现 `JSON.parse(row.segments_json)`；`backend/app/db.py` `get_lecture` 同样裸解析 | 批次 0.2 收紧 target 规则后，历史缓存仍可绕过新规则直接返回 |
| P2 | 缓存内容不做任何结构校验 | 旧实现解析后直接 `Response.json({segments})` | 非法 target、空 text、非字符串字段都会被当成讲稿播放，高亮框指向不存在的元素 |
| P3 | `JSON.parse` 无保护 | 旧实现 | 缓存 JSON 损坏时抛出未捕获异常，返回 500 |
| P4 | 列值为 `null` 时返回 `segments: null` | 旧实现 | 前端拿到非数组，状态机停在 loading |
| P5 | 缓存写入使用 `DELETE` + `INSERT` | 旧实现 | DELETE 成功而 INSERT 失败时缓存被清空；并发下较早的结果可能覆盖较晚的结果 |
| P6 | 缓存读取失败与缓存不存在无法区分 | 旧实现 | 读取失败会被当成未命中，触发一次无意义的模型调用 |
| P7 | 前端收到空讲稿时状态卡在 `loading` | `useLecture.ts` 旧实现 | 页面永远转圈，且上一页讲稿与高亮残留 |
| P8 | 换页时不清空上一页讲稿 | `useLecture.ts` 旧实现 | 加载期间与空讲稿都会显示上一页文本与高亮 |
| P9 | 前端对响应结构不做校验 | `lib/api.ts` 旧实现 | 任何形状的 `segments` 都会进入播放链路 |
| P10 | 平台数据库客户端能力未知 | `DbQuery` 只暴露 `select/eq/order/limit/insert/update/delete`；`./_qoder/backend.mjs` 不在仓库内 | 无法假定 upsert、事务或跨实例锁 |

平台能力结论：**没有 upsert、没有事务、没有唯一约束接口**。本批次据此选择了「不删除、只条件更新」的写入策略，并在下文第 5 节如实记录并发边界。

---

## 2. 修改文件清单

### 2.1 本批次新增

| 文件 | 说明 |
| --- | --- |
| `frontend/functions/lectureCache.ts` | 缓存格式版本常量、读取判定 `readLectureCache`、序列化 `serializeLectureCache`、安全写入 `saveLectureCache` |
| `frontend/functions/tests/lecture_cache.test.ts` | A 组 22 项 + B 组 17 项（内存假库 + 假 LLM） |
| `frontend/tests/harness.ts` | 前端极简断言与用例注册（与云端 harness 相互独立） |
| `frontend/tests/hooks_host.ts` | 最小 hooks 宿主（useState / useRef / useCallback / useEffect） |
| `frontend/tests/use_lecture.test.ts` | C 组 15 项 + 汇总 + E 组 5 项 |
| `frontend/tests/run_node.cjs` | 前端测试运行器（sucrase 转译 + 假 api / 假定时器 / 假 Audio / 假 speechSynthesis / 假 fetch） |

### 2.2 本批次修改

| 文件 | 改动 |
| --- | --- |
| `frontend/functions/lecture.ts` | 仅导出 `MAX_SEGMENTS`、`MAX_TEXT_LENGTH`、`warn`，规则与生成逻辑**未改动** |
| `frontend/functions/routes.ts` | 讲稿路由重写：带版本读取、失效判定、按页重新生成、in-flight 去重、安全写入、结构化日志；移除 DELETE + INSERT |
| `frontend/functions/tests/routes_lecture.test.ts` | 仅把缓存命中夹具改成 v2 封装，**断言未删未改** |
| `frontend/lib/api.ts` | `fetchLecture` 增加边界校验（数组 + 每段 `text` 非空字符串、`target` 字符串），非法响应抛 `GenerateError("invalid_response")` |
| `frontend/lib/useLecture.ts` | 新增 `empty` 状态；换页清空讲稿；`playSegment` 无段落时停止语音并回到 `empty`；`advance` 空讲稿守卫 |
| `frontend/components/LecturePanel.tsx` | 新增 `empty` 状态标签与提示文案「当前页面没有可讲解内容。可以切换到其他页面继续讲解。」 |

### 2.3 未改动

- `frontend/components/SlideView.tsx`（DOM 真值来源，sha256 `e5d10b4f8e438854f8c7d1c7797761416497f36367590ebdf7ab081985e91bf1` 与批次 0.2 一致）
- `backend/**` 全部文件（批次 0.3 不涉及后端代码）
- `frontend/out/`（静态导出目录，mtime 仍为 2026-12-09 04:29，未重新生成）

---

## 3. 缓存格式设计

### 3.1 版本封装

```
{"version": 2, "segments": [{"text": "...", "target": "..."}]}
```

- 版本常量集中在 `frontend/functions/lectureCache.ts`：`export const LECTURE_CACHE_VERSION = 2;`
- 改动 segments 结构、字段含义或 target 规则时必须递增该常量，旧缓存会被判为过期并按页重新生成
- **API 对前端仍返回裸数组** `{slide_index, segments}`，版本封装不外泄（测试 B03 断言响应体不含 `version`）

### 3.2 读取判定（`readLectureCache(raw, slide)`）

判定顺序固定，任何一项不通过都不返回给前端，也**绝不把非法 target 改写成其他 target**：

| 判定 | 结果 |
| --- | --- |
| 列值不是字符串 | `invalid: not_string` |
| `JSON.parse` 抛错 | `invalid: json_syntax` |
| 顶层是数组 | `stale: legacy_array`（version 记为 1） |
| 顶层不是对象（`null`、字符串、数字） | `invalid: not_object` |
| `version` 缺失或非数字 | `invalid: version_missing` |
| `version` 不是整数 | `invalid: version_invalid` |
| `version !== 2` | `stale: version_mismatch` |
| `segments` 不是数组 | `invalid: segments_not_array` |
| 段数 > 16 | `invalid: too_many_segments` |
| 某段不是对象 | `invalid: segment_not_object`（带 `index`） |
| `target` 不是字符串 | `invalid: target_not_string`（带 `index`） |
| `text` 不是字符串 | `invalid: text_not_string`（带 `index`） |
| `text` 去空白后为空 | `invalid: text_empty`（带 `index`） |
| `text` 长度 > 200 | `invalid: text_too_long`（带 `index`） |
| `target` 不在 `allowedTargets(slide)` 中 | `invalid: target_not_in_dom`（带 `index` 与截断后的 target） |
| 命中但缓存为空、而本页有可讲解元素 | `stale: empty_but_refs_exist` |
| 全部通过 | `hit`（只保留 `text` 与 `target`，多余字段被剥离） |

**与任务书的偏差（已记录）**：任务书把「无重复 target」列为校验项。实现选择**重复 target 只计数告警、不判失效**，理由是批次 0.2 的讲稿规则明确允许同一元素被讲多次（开场与小结都可以是 `title`，`generateLecture` 的自动补漏也只按「是否覆盖」判断）。若把重复判为非法，则每一份合规讲稿都会在下次请求时失效，触发无限重新生成，直接违反验收标准第 3 条「新缓存命中且不重复调用 LLM」。命中时的重复数量通过 `lecture_cache_duplicate_targets` 告警暴露，可在监控侧观察。

---

## 4. 缓存失效行为

### 4.1 路由行为

1. 读取课件行（`getRow`），页码校验保持原有 400 / 404 语义
2. 读取缓存行 `select("segments_json,created_at").eq(deck_id).eq(slide_index).limit(1)`；**读取失败由 `rows()` 抛出 503 `storage_error`，绝不当作缓存未命中**（测试 B07）
3. 命中：直接返回缓存讲稿，不调用 LLM、不写库（测试 B01）
4. 过期 / 损坏：记录结构化告警后，**只重新生成当前请求的这一页**，调用 `generateLecture(...)`
5. 生成失败：`LLMError` 转换为 503 并带原始错误码，**不退回旧讲稿、不改写缓存**（测试 B08）
6. 生成成功：`saveLectureCache(...)` 按当前版本写回；写入失败只记录告警，**仍然返回 200 与新讲稿**（测试 B09）
7. 响应始终是 `{slide_index, segments}` 裸数组

### 4.2 结构化日志

只记录定位字段，不记录讲稿正文、完整 `explanation`、凭证或连接串：

```
lecture_cache_stale / lecture_cache_invalid
  { deck_id, slide_index, cache_version, reason, segment_index?, target? }
lecture_cache_duplicate_targets
  { deck_id, slide_index, cache_version, duplicates }
lecture_cache_write_skipped / lecture_cache_write_failed
  { deck_id, slide_index, cache_version, reason }
```

`target` 记录前先截断到 64 字符；非字符串 target 只记录类型描述（沿用批次 0.2 的 `describeNonString`）。测试 B17 断言日志含事件与定位字段，且不含讲稿正文与凭证。

### 4.3 未做的事

- 没有批量遍历历史课件、没有批量重新生成、没有清空或批量删除任何缓存
- 旧缓存只在**被请求到的那一页**上重新生成

---

## 5. 并发安全

平台数据库客户端没有 upsert、没有事务、没有唯一约束接口，`./_qoder/backend.mjs` 也不在仓库内，因此**没有虚构任何事务能力**。

### 5.1 写入策略：绝不删除

- 已有行：`UPDATE ... eq(deck_id).eq(slide_index).eq(created_at, 本次读到的那一行的 created_at)`
  - 命中 ≥1 行 → `saved`
  - 命中 0 行 → 重新读取；若对方写入的是**有效当前版本缓存** → `skipped: newer_cache_present`（较早的结果不覆盖较晚的结果，测试 B15）；若仍是过期内容 → 无条件 `UPDATE` 覆盖（测试 B16）
- 无行：`INSERT`；若因唯一约束冲突失败 → 重新读取确认，有效则跳过，否则退回无条件 `UPDATE`
- **任何路径都没有 `delete`**（测试 B09 / B15 / B16 断言 `delete:lectures` 不出现）

### 5.2 生成去重

`application()` 内维护 `Map<"${deckId}:${index}", Promise<LectureSegment[]>>`，同一实例内同一页的并发请求共享同一次生成（测试 B10）；不同页互不干扰（测试 B11）。

### 5.3 明确记录的并发风险

- 去重**只在同一个 Edge Function 实例内生效**，跨实例不保证；跨实例并发时可能各自生成一次，最终由第 5.1 节的条件更新决定谁生效
- 条件更新依赖 `created_at` 字符串相等，依赖数据库对 `created_at` 的原样存储；若平台改写时间戳精度，条件更新会退化为「0 行 → 重新读取 → 判定」，不会破坏已有缓存
- 没有跨请求锁，也没有跨实例锁；本批次**没有**假定它们存在

---

## 6. 前端状态机

### 6.1 状态

`idle | loading | playing | paused | between | finished | empty | error`，新增 `empty`。

### 6.2 空讲稿路径

`playPage(i)`：

1. `haltAudio()` + 令牌 `token = sessionRef.current`
2. `onPageSync(i)`
3. `patch({ active: true, pageIndex: i, segIndex: 0, segments: [], status: "loading", error: null })` —— **换页瞬间清空上一页讲稿**，加载期间与空讲稿都不残留旧文本与旧高亮
4. 命中客户端缓存则跳过请求；否则 `fetchLecture(deckId, i, ctrl.signal)`
5. 令牌与存活检查：`!alive.current || !st.current.active || token !== sessionRef.current` 直接返回
6. `segments.length === 0` → `patch({ segments: [], segIndex: 0, status: "empty", error: null })` 并 return：**结束 loading、不调用 `playSegment(0)`、不启动语音、不生成默认讲稿、不高亮**
7. 否则正常播放

`playSegment(i)` 额外守卫：取不到段落时 `haltAudio()` + 回到 `empty`，绝不启动 TTS。`advance()` 在 `!s.active || !s.segments.length` 时直接返回。

`highlight` 只在 `playing` / `paused` 且有对应段落时返回 target，空讲稿下恒为 `null`，因此 SlideView 的高亮框会被清除。

### 6.3 竞态保护

- 请求令牌 `sessionRef` + `AbortController`：换页时 `haltAudio()` 会中止上一页请求并使旧令牌失效
- 旧请求晚返回或晚失败：令牌不匹配 → 直接返回，不改写状态、不写错误文案（测试 C05 / C06）
- 组件卸载：effect cleanup 置 `alive.current = false`、停止音频、释放 blob URL，之后不再有任何状态更新（测试 C12）

### 6.4 边界校验

`fetchLecture` 在返回前校验 `segments` 是数组且每段 `text` 为非空字符串、`target` 为字符串，否则抛 `GenerateError("invalid_response")`，由 `playPage` 落到 `error` 状态。

### 6.5 界面

`LecturePanel.tsx` 新增 `empty` 状态标签「本页无可讲解内容」与提示「当前页面没有可讲解内容。可以切换到其他页面继续讲解。」

---

## 7. 测试结果

### 7.1 实际执行的测试

| 测试 | 命令 | 结果 |
| --- | --- | --- |
| 云端 Node mock 全量（含真实 SlideView SSR DOM 复核） | `node frontend/functions/tests/run_node.cjs --fixture <fixture.json> --json <out.json>` | **79 通过 / 0 失败**，DOM 复核 870 例 0 不一致 |
| 前端状态测试 | `node frontend/tests/run_node.cjs` | **21 通过 / 0 失败**，0 未处理 Promise 拒绝 |
| 后端 pytest 回归 | `python -X utf8 -m pytest -q`（`backend/`） | **246 通过 / 0 失败**，11.49 秒 |
| 前端类型检查 | `npx tsc --noEmit --incremental false`（`frontend/`） | 退出码 0 |
| 云端函数与测试类型检查 | `npx tsc --noEmit --strict --allowImportingTsExtensions ... functions/*.ts` | 退出码 0 |

### 7.2 云端 79 项分布

| 套件 | 通过 |
| --- | --- |
| 云端 generateLecture（mock chatJson，批次 0.2 原有） | 17 / 17 |
| A 讲稿缓存格式（`readLectureCache`） | 22 / 22（要求 16 项 + 6 项补充） |
| B 讲稿缓存生成与读取（路由 + 假库 + 假 LLM） | 17 / 17（要求 14 项 + 3 项补充） |
| 云端讲稿路由（mock 数据库，批次 0.2 原有） | 7 / 7 |
| 云端 target 规则（批次 0.2 原有） | 16 / 16 |

A 组覆盖 A01–A22（要求 16 项 + 6 项补充）；B 组覆盖 B01–B17（要求 14 项 + 3 项补充）。所有 LLM 均为 mock：测试启动时删除 `LLM_API_KEY` 等环境变量并替换 `globalThis.fetch`，数据库为内存假库。

### 7.3 批次 0.2 成果保留情况

| 指标 | 批次 0.2 基线 | 本次 |
| --- | --- | --- |
| matrix 用例 | 281，0 多报 / 0 少报 / 0 重复 / 0 不存在 / 0 顺序不一致 | 一致 |
| contract 用例 | 52 | 一致 |
| 人工 expected 契约 | 52，0 失败 | 一致 |
| history 用例 | 137 | 一致 |
| random 用例 | 400 | 一致 |
| 真实 SlideView SSR 对照 | 870 例 | 870 例，0 不一致 |
| Python target 回归（集合 + 顺序） | 870 | 870，0 不一致 |
| 纯函数（不修改传入 slide） | 870，0 被修改 | 一致 |
| 覆盖版式 | 14 个，缺失 0 | 一致 |
| 合计 | 870 | 870 |

**没有为了让新测试通过而删除旧测试、降低断言或修改人工 expected。** 唯一的夹具改动是 `routes_lecture.test.ts` 的缓存命中用例改用 v2 封装（因为旧数组缓存按新规则不再直接返回），断言本身未变。

### 7.4 前端 21 项

C 组 15 项（C01–C15，覆盖任务书要求的 12 项 + 3 项补充）+ 汇总 1 项 + E 组 5 项（真实 `lib/api.ts` + 假 fetch 的边界测试）。

关键指标（`frontend.state`）：

| 指标 | 值 |
| --- | --- |
| 空讲稿场景 | 5 |
| 空讲稿触发语音请求 | 0 |
| 空讲稿创建音频 | 0 |
| 空讲稿启动浏览器语音 | 0 |
| 空讲稿产生高亮 | 0 |
| 空讲稿残留或编造讲稿 | 0 |
| 空讲稿卡在 loading | 0 |
| 旧请求覆盖新状态 | 0 |
| 旧请求触发语音 | 0 |
| 卸载后状态更新 | 0 |

### 7.5 变异检查（确认测试能抓住回归）

对修复代码做了 3 处故意破坏，测试全部失败，文件均已还原（sha256 与变异前一致）：

| 变异 | 失败数 | 失败用例 |
| --- | --- | --- |
| M1 去掉空讲稿分支与 `playSegment` 兜底 | 7 | C02 / C08 / C09 / C10 / C14 / 汇总 / E05，并出现 1 个未处理拒绝 |
| M2 换页时不清空上一页讲稿 | 1 | C09 |
| M3 api 边界不再校验段结构 | 1 | E03 |

M1 精确变异后，正常播放用例（C01 / C07 / C11 / C15）仍然通过，说明空讲稿用例是针对性断言而非连带失败。

### 7.6 测试基础设施的局限（如实记录）

- 前端测试使用**自写的最小 hooks 宿主**，不是真实 React，也没有 jsdom。它按 React 的常见语义实现状态更新、依赖比较、effect cleanup 与卸载，但**不覆盖** React 的批量更新与调度细节。
- `advance()` 的空讲稿守卫（`!s.segments.length`）是防御性代码，在当前状态机下不可达（空讲稿不会创建音频，也就没有 `onended` 回调），因此**没有直接测试覆盖**。
- 平台注入的 `./_qoder/backend.mjs`、`storage.mjs` 不在仓库内，数据库客户端的真实行为（唯一约束、错误码、返回值形状）**无法验证**，测试中的假库按「与本地 SQLite 一致的 `(deck_id, slide_index)` 唯一」模拟。

---

## 8. 性能数据

实测环境：本机 Node v26.2.0，单进程；云端测量使用内存假库与**立即返回的假 LLM**，前端测量使用假 api 与假 TTS。**均不含真实模型延迟与网络延迟。**

### 8.1 缓存读取判定（870 个 fixture 用例 × 20 轮）

| 形态 | 平均每轮 | 折合每页 |
| --- | --- | --- |
| 当前版本命中 | 1.4939 ms | 1.717 µs |
| 旧数组（过期） | 0.5763 ms | 0.662 µs |
| JSON 语法损坏 | 6.1189 ms | 7.033 µs |
| target 不在 DOM | 0.7381 ms | 0.848 µs |

JSON 损坏路径更慢，是因为 `JSON.parse` 抛出异常；绝对值仍在微秒级。

### 8.2 路由（假库 + 假 LLM）

| 场景 | 样本 | 平均 | 中位 | 最快 | 最慢 |
| --- | --- | --- | --- | --- | --- |
| 当前版本命中 | 200 | 0.0633 ms | 0.0436 ms | 0.0358 ms | 1.001 ms |
| 旧版本失效 → 重新生成 | 100 | 0.1807 ms | 0.115 ms | 0.0766 ms | 2.2261 ms |
| JSON 损坏 → 重新生成 | 100 | 0.1304 ms | 0.1175 ms | 0.0788 ms | 0.4165 ms |

- 命中路径每次请求 2 次数据库操作（`select:decks`、`select:lectures`），**0 次 LLM 调用**
- 重新生成路径的耗时**不含真实模型延迟**；真实环境下的主导成本是模型调用本身，本批次没有改变这一点

### 8.3 并发

同一实例内 8 个同页并发请求：**1 次 LLM 调用**，总耗时 0.438 ms，8 个响应全部 200 且讲稿一致，写入后仍只有 1 行缓存。

### 8.4 前端状态切换（200 次）

| 场景 | 平均 | 中位 | 最快 | 最慢 | 最终状态 |
| --- | --- | --- | --- | --- | --- |
| 空讲稿 loading → empty | 0.0345 ms | 0.0118 ms | 0.009 ms | 2.1993 ms | `empty` |
| 正常讲稿 loading → playing | 0.0268 ms | 0.0167 ms | 0.0115 ms | 0.8531 ms | `playing` |

### 8.5 兼容性检查结论

- 未引入不必要的 LLM 调用：命中路径 0 次调用；并发同页 1 次
- 当前版本缓存不会被重复生成：命中即返回
- 旧缓存只重新生成**当前请求的那一页**，没有批量任务
- 每次请求固定 2 次数据库查询（课件行 + 缓存行），没有新增无意义查询

---

## 9. 数据库安全

### 9.1 线上数据库

- **未连接、未写入、未执行 DDL**
- 未清空线上讲稿缓存、未批量删除、未批量重新生成

### 9.2 本地库 `backend/data/zhike.db`

本批次**没有修改任何 `backend/` 下的代码**，因此不存在写入本地库的代码路径。会话期间本地库出现两类变化，如实记录：

1. **运行中的本地后端写入了新数据**（非批次 0.3 所为）
   - 变化：课件 9 → 10，讲稿行 18 → 21，讲稿段 119 → 139
   - 新增内容：课件 `c05ea5b964d5`（「一次函数：从生活变化到直线图象」，提示词「数学一次函数教学」，创建于 `2026-12-13T14:54:35Z`）及其第 14 / 0 / 1 页讲稿（`14:55:02Z`–`14:55:19Z`）
   - 增量完全由这 3 行解释（8 + 6 + 6 = 20 段），没有删除或改写既有行
   - 本批次全程未调用本地 API、未打开浏览器、未点击「讲解」；该写入来自正在运行的本地服务（PID 26916，127.0.0.1:8000）
2. **我的只读核对产生了附属文件**
   - 使用 `file:...?mode=ro` 只读 URI 打开本地库做核对时，SQLite 在 WAL 模式下生成 / 更新了 `zhike.db-shm`（32 KB）与空的 `zhike.db-wal`（0 字节）
   - 主库文件大小（479232）与 mtime（2026-12-13 06:55:19）未变，内容未变
   - 这些附属文件未被我删除，避免影响正在运行的本地服务

### 9.3 受保护数据校验

| 项 | 结果 |
| --- | --- |
| `441df7ca51db` slide 0 | created_at `2026-12-13T13:14:41.865730+00:00`，segments_json sha256 前缀 `04cf5b9a0ee7`，与批次 0.2 记录一致 |
| `441df7ca51db` slide 1 | created_at `2026-12-13T13:14:42.360798+00:00`，segments_json sha256 前缀 `dd23588dde45`，与批次 0.2 记录一致 |
| pytest 前后主库 sha256 | 均为 `3e7746c6e71dbf8922f03b9a12ddefcf2a1a126d0ded4ba63191150ce852b1e9`，未变化 |
| 本地库现有讲稿行格式 | 21 行**全部是旧版裸数组**，批次 0.3 的新版本封装尚未写入任何一行（符合预期：未发布、未批量重写） |

### 9.4 运行中的服务

- 本地 uvicorn（PID 26916，127.0.0.1:8000，指向生产本地库）：**未重启、未调用**
- `next dev`（3000 端口）：**未重启、未构建**；`frontend/out/` 未重新生成
- 类型检查使用 `--incremental false`，未写入 `tsconfig.tsbuildinfo`

---

## 10. 未解决问题

| 编号 | 问题 | 状态 |
| --- | --- | --- |
| U1 | Deno 运行时未验证 | 本机没有 Deno，云端函数只能用 Node + sucrase 转译执行；`Deno.serve`、`Deno.env` 与平台注入模块的运行时行为未验证 |
| U2 | 平台数据库客户端能力未验证 | `./_qoder/backend.mjs` 不在仓库内；唯一约束、错误码、`.update().select()` 返回行数均按假库假设 |
| U3 | 线上缓存内容未检查 | 未连接线上数据库，无法确认线上有多少旧格式缓存 |
| U4 | 真实浏览器未验证 | 未启动浏览器、未点击「讲解」；前端空讲稿提示、TTS 停止、高亮清除的**真实渲染效果**未验证 |
| U5 | 跨实例并发未验证 | in-flight 去重只在单实例内生效；跨实例可能重复生成（不会破坏缓存，但会多花模型调用） |
| U6 | 重复 target 只告警不失效 | 与任务书「无重复 target」校验项有偏差，理由见第 3.2 节 |
| U7 | 写入失败仍返回 200 | 选择「不让用户因缓存写入失败而拿不到讲稿」，缓存保留旧值并记录告警 |
| U8 | 旧缓存首次访问会触发一次模型调用 | 按页惰性重新生成；未做批量重写，因此历史课件的首次讲解会有一次生成延迟 |
| U9 | `advance()` 空讲稿守卫无直接测试 | 防御性代码，当前状态机下不可达 |
| U10 | 前端测试非真实 React | 使用自写 hooks 宿主，不覆盖 React 调度细节 |

---

## 11. 发布判断

| 判断项 | 结论 | 依据 |
| --- | --- | --- |
| 代码修复是否通过 | **通过（本地可验证范围）** | 云端缓存读写、失效判定、并发写入策略、前端空讲稿状态机均已实现并通过测试 |
| 本地回归是否通过 | **通过** | pytest 246 / 0 失败；前端 21 / 0 失败；`tsc` 两处均退出码 0 |
| 云端 Node mock 是否通过 | **通过** | 79 / 0 失败，其中批次 0.2 原有 40 项全部继续通过，DOM 复核 870 例 0 不一致 |
| Deno 运行时是否通过 | **未验证** | 本机无 Deno；Node + sucrase 只能验证逻辑，不能验证 Deno 运行时与平台注入模块 |
| 真实浏览器是否通过 | **未验证** | 本次未启动浏览器、未触发任何真实讲解流程 |
| 生产发布是否允许 | **不允许（本次也不发布）** | 线上行为未验证；发布属于后续批次，需先完成 Deno 运行时与真实浏览器验收 |

**本报告中的所有通过结论都只代表本地代码与测试通过，不代表线上 AI 老师已经修复。**

---

## 12. 最终结论

- **批次 0.3 结论：有条件通过。** 代码修复在本地可验证范围内全部完成并通过测试；条件是 Deno 运行时与真实浏览器两项验收尚未完成。
- **已解决**：缓存版本识别、旧缓存不绕过批次 0.2 新规则、新缓存带明确版本、过期缓存按页重新生成、缓存 JSON 损坏安全恢复、缓存写入失败不破坏已有缓存、API 返回格式保持前端兼容、空讲稿不再卡 loading、空讲稿不启动 TTS、空讲稿不产生虚假讲稿与高亮、快速切页无旧请求污染、正常播放流程无回归、批次 0.2 原有测试全部继续通过、无未经授权的线上或生产数据操作。
- **仍存在**：Deno 运行时未验证、平台数据库客户端能力未验证、线上缓存内容未检查、真实浏览器未验证、跨实例并发可能重复生成、重复 target 只告警不失效、写入失败仍返回 200。
- **真实执行并通过的测试**：云端 Node mock 79 项（含真实 SlideView SSR 对照）、前端状态 21 项、后端 pytest 246 项、两处类型检查、3 处变异检查。
- **无法验证的环境**：Deno 运行时、平台注入的数据库 / 存储模块、线上数据库内容、真实浏览器。
- **是否具备进入批次 0.4 真实浏览器验收的条件：具备。** 代码与测试已就绪，前端空讲稿状态、TTS 停止与高亮清除都可以在浏览器中直接观察。

### 进入批次 0.4 前的注意事项

1. 浏览器验收若连接本地 8000 端口，**点击「讲解」会写入 `backend/data/zhike.db`**（会话期间已观察到一次这样的写入）。若需要保持本地库不变，请使用独立的测试数据库（例如覆盖 `DB_PATH` 启动一个测试实例），不要复用当前运行中的服务。
2. 本地库现有的 21 行讲稿全部是旧版裸数组，浏览器验收时会观察到「首次讲解触发一次重新生成」的预期行为，这是设计如此，不是故障。
3. 建议在验收时同时观察结构化日志中的 `lecture_cache_stale`、`lecture_cache_invalid`、`lecture_cache_write_skipped`、`lecture_cache_write_failed` 事件，确认线上实际分布。

---

## 附录 A：复现命令

```bash
# 云端 Node mock 全量（含真实 SlideView SSR DOM 复核）
node frontend/functions/tests/run_node.cjs \
  --fixture C:/Users/Admin/AppData/Local/Temp/lecture_fixture.json \
  --json C:/Users/Admin/AppData/Local/Temp/b03/cloud_run_full.json

# 前端讲稿状态测试
node frontend/tests/run_node.cjs

# 后端回归（全部使用临时数据库）
cd backend && python -X utf8 -m pytest -q

# 类型检查
cd frontend && npx tsc --noEmit --incremental false
npx tsc --noEmit --strict --target ES2022 --module ESNext --moduleResolution bundler \
  --allowImportingTsExtensions --lib esnext,dom --skipLibCheck --types node \
  functions/lecture.ts functions/lectureCache.ts functions/routes.ts functions/types.ts \
  functions/tests/*.ts
```

## 附录 B：关键文件 sha256（本次会话结束时）

| 文件 | sha256 |
| --- | --- |
| `frontend/lib/useLecture.ts` | `3504a79f03f12185f5e740733646f6b02ca74c35a27a9acc5dc3ee96076bd235` |
| `frontend/lib/api.ts` | `06e422931c5c5007caa8888fa608c966a61fe1ae5323ff67837995d7dbd0b218` |
| `frontend/components/SlideView.tsx` | `e5d10b4f8e438854f8c7d1c7797761416497f36367590ebdf7ab081985e91bf1`（未改动） |
| `backend/data/zhike.db` | `3e7746c6e71dbf8922f03b9a12ddefcf2a1a126d0ded4ba63191150ce852b1e9` |

## 附录 C：性能测量脚本

性能数据由一次性脚本实测得到，脚本未写入仓库（位于 `C:\Users\Admin\AppData\Local\Temp\b03\perf_cache.cjs`），使用与测试相同的转译方式、内存假库与假 LLM / 假 api。
