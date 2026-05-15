<div align="center">

# 小说框架提取与结构重组系统

**产品需求文档 · v3.0 · 2026-04-17 · 内部机密**

</div>

---

## 1 产品概述

本系统将本地完本小说 TXT 文件批量上传至云端，由大语言模型自动完成框架提取、结构重组与 60 章梗概输出，生成可下载、可审核、可扩写的纯文本纲要文件。系统仅供内部使用，不对外开放。

**核心目标：** 将约 5,000 本完本小说转化为标准化 60 章纲要资产，日均稳定处理 20–80 本。

**输入：** 本地 TXT，单文件 ≤ 5MB，5,000–1,000,000 字，章节数不固定，允许无章节标识。
第一人称：用「我」讲故事，代入感最强，但信息受限，只能写到叙述者所知所见所感。
第三人称有限视角：用「他/她」，但紧贴一个角色内心，兼顾代入感和叙事灵活性，适合大多数类型小说。
第三人称全知 / 客观：
全知：上帝视角，信息量最大，适合人物多、格局大的故事。

客观：像摄像机，只写行为和对话，冷静克制，但对作者技巧要求较高。
**输出：** 每本小说一份 TXT，含风格分析、故事框架、人物网络、世界观、主线梳理、阶段划分及第 01–60 章逐章梗概。
统一为第三人称有限视角：用「他/她」，但紧贴一个角色内心，兼顾代入感和叙事灵活性，适合大多数类型小说。

**不做：** 对外 API · 非 TXT 输入 · ZIP 打包下载 · 全文复写/续写 · 公众注册 · 虚构内容机器验证。

---

## 2 架构原则

当原则冲突时，按编号优先级裁决。

| # | 原则 | 含义 |
|:---:|---|---|
| P1 | 覆盖完整 > 质量完美 | 允许带瑕疵完成，不允许带空缺完成；质量不足以降级态标记 |
| P2 | 标记而非修正 | 自动处理只做一次，不递归修复；问题标记留给人工 |
| P3 | Worker 不等待用户 | 异常出口仅"降级继续"或"写终态退出"，绝不挂起 |
| P4 | 生成与清洗解耦 | 格式正确性由后端解析与 F 阶段兜底，不依赖模型 |
| P5 | 网络重试 ≠ 业务重试 | HTTP 429/502/503 由基础设施层处理，不计入业务失败 |
| P6 | 能规则就不用模型 | 校验、格式检查优先使用后端规则脚本 |

---

## 3 用户与权限

无注册功能，管理员通过数据库写入用户。前后端完全分离。

| 角色 | 权限 |
|---|---|
| 管理员 | 维护用户、创建/管理模型方案、配置余额阈值、触发手动重启 |
| 普通用户 | 上传文件、选择预设模型方案、查看状态、审核章节、单章重生成、下载结果 |

用户创建任务时从管理员预设的模型方案中选择一个，**启动后冻结，不可切换**。

---

## 4 核心业务规则

### 4.1 60 章硬约束

无论原始小说字数或章节数，输出**硬性为 60 章**。F 阶段可组装的 `is_active` 章节不足 60 → `FAILED`。

### 4.2 处理档位与字数校验（唯一口径）

> **历史注:** Stage E 当前不再按档位区分字数阈值,统一采用 **1100-2500** 单章硬窗口与 **70k-150k** 全本审计。下表保留作为历史记录;具体新口径见本节 4.2.x 小段。

| 档位 | 字数范围 | 正常下限 | 低密度区间（不标记） | 异常下限（标记 flagged） |
|---|---|:---:|:---:|:---:|
| 短篇 | 5,000–50,000 字 | 100 字 | 50–99 字 | < 50 字 |
| 标准篇 | > 50,000–1,000,000 字 | 300 字 | — | < 300 字 |

- 关键转折章接近 500 字上限
- 空章节（0 字）触发节点卡回填，标记 `node_card_fill`，参与 `DONE_DEGRADED` 判定
- E 阶段与 F 阶段使用同一套标准

### 4.2.x 当前字数口径(2026-05-15)

| 维度 | 阈值 | 越界处理 |
|---|---|---|
| 单章 | 1100-2500 字(目标 1800) | Stage E 回炉 ≤2 次,仍越界则挂 `word_count` flag |
| 全本 | 70,000-150,000 字 | Stage F 在末章(`chapter == 60`)挂 `novel_too_short` / `novel_too_long` flag |

全本越界仅触发 `DONE_DEGRADED`,**不阻断下载**,**不递归回 Stage E 重生**,**不参与 31 章熔断**(三个 flag `word_count` / `novel_too_short` / `novel_too_long` 都在 `NON_BREAKER_FLAGS` 内)。

### 4.3 去重

文件内容 SHA-256 为唯一标识。相同内容不同文件名 = 重复；相同文件名不同内容 = 新文件。默认允许重复处理。

### 4.4 任务终态

| 终态 | status | 含义 | 可下载 |
|---|---|---|:---:|
| 质量合格 | `DONE` | 60 章全部通过，无 flagged/回填/降级 | ✅ |
| 结构完整 | `DONE_DEGRADED` | 完整可下载，但存在 flagged/回填/降级/consistency_flag | ✅ |
| 失败 | `FAILED` | 重试耗尽或章节不足 60 | ❌ |
| 超限 | `OVERLIMIT` | Token 超出上限 | ❌ |
| 质量异常 | `QUALITY_ERROR` | E 阶段 flagged ≥ 31 章触发熔断 | ❌ |

**终态判定（F 阶段封装后顺序执行）：**

1. `is_active` 章节 ≠ 60 → `FAILED`
2. 任意 `is_active` 版本 `flag_reason` 非空 → 降级
3. 任意节点卡 `quality = degraded` → 降级
4. 任意 Beat Sheet `consistency_flag = true` → 降级
5. 任一降级 → `DONE_DEGRADED`；全部通过 → `DONE`

`QUALITY_ERROR` 仅在 E 阶段触发，F 阶段不再重复检查。

---

## 5 基础设施层

所有模型调用统一经过调用层，不暴露给业务逻辑。

### 5.1 限流

全局令牌桶（按供应商 TPM/RPM），统一 FIFO 队列，单任务不抢占。B 阶段单书最大并发 10 切片，仍受令牌桶约束。

### 5.2 HTTP 重试

429/502/503 指数退避：初始 1s → ×2 → 上限 60s → 最多 6 次 → 耗尽后报业务失败。

### 5.3 Token 保护

- 中文 1.5 token/字，安全输入 = context window × 80%
- 切片实际长度服从系统内所有 B 阶段模型中最小安全窗口，超出自动缩短并段落对齐，保证 `slice_units` 按 `file_hash` 跨任务复用

**启动预检：**

| 时点 | 检查 | 条件 | 处理 |
|---|---|---|---|
| 上传 | 文件大小 | > 5MB | 拒绝 |
| 启动 | 字数下限 | < 5,000 | 拒绝 |
| 启动 | 字数上限 | > 1,000,000 | 拒绝 |
| 启动 | 编码 | 转 UTF-8 失败 | 拒绝 |

**执行上限：** 短篇 500K tokens / 标准篇 2M tokens。仅统计当前 `run_no`，不含 HTTP 层重试和历史轮次。超限 → `OVERLIMIT`，已生成内容保留。

### 5.4 Worker 隔离

多书并发 2–4 本，每本 `task_id` 完全隔离，每次调用无历史上下文、不共享 prompt 状态、不跨任务缓存。Redis Stream + ACK，Worker ≥ 2 实例。

---

## 6 任务状态机

`tasks.status` 为唯一状态源，不另设 `stage` 字段：

```
UPLOADED → PROCESSING_B → PROCESSING_C → PROCESSING_D → PROCESSING_E → PROCESSING_F
  → DONE | DONE_DEGRADED | FAILED | OVERLIMIT | QUALITY_ERROR
```

子阶段进度通过 `token_logs.stage` 反查，E 阶段分组进度通过 `tasks.e_group_done` 持久化。

**`completed_at` 规则：** 首次到终态时写入，已存在不覆盖；手动重启时清空；人工审核不改写。

---

## 7 数据模型

### 7.1 表概览

| 表 | 职责 | 关键约束 |
|---|---|---|
| `slice_units` | 切片元数据（按 `file_hash` 复用） | PK: `{hash前8}-{start}-{end}` |
| `node_cards` | 摘要节点卡 | `UNIQUE(task_id, slice_id)` |
| `tasks` | 任务主表 | status 唯一状态源 |
| `model_plans` | 模型方案 | 任务启动后冻结 |
| `task_analysis` | 骨架分析 | `UNIQUE(task_id)` |
| `beat_sheets` | Beat Sheet | `UNIQUE(task_id, chapter)` |
| `chapter_versions` | 章节多版本 | `UNIQUE(task_id, chapter, version)` |
| `global_constants` | 全局常数索引 | `UNIQUE(task_id)` |
| `token_logs` | Token 消耗 | 按 `run_no` 区分轮次 |
| `audit_logs` | 人工操作审计 | 记录所有审核操作 |

### 7.2 关键约束

**`chapter_versions.is_active`**：无数据库默认值，插入时必须显式赋值。同一 `task_id + chapter` 仅允许一条为 `true`，通过事务内先置 `false` 再置 `true` 保证一致。

**`flag_reason`**：JSON 数组，可含 `new_character` | `word_count` | `node_card_fill` | `placeholder_beat`。

**`node_cards.content_json`**：统一 4 字段（`event_main`、`char_changes`、`stage_end`、`char_list`），降级卡非必填字段为空串/空数组。

完整 DDL 见[附录 A](#附录-a-完整-ddl)。

---

## 8 模型配置

支持 Anthropic、Moonshot、Google 三家。管理员在 `model_plans` 按阶段配置主模型与兜底模型：

| 阶段 | 推荐特性 |
|---|---|
| B | 长上下文理解 |
| C / D | 结构归纳与规划 |
| E | 输出稳定性 |

兜底模型仅在该阶段业务重试全部失败后启用一次。供应商无余额 API，管理员手动配置阈值。

---

## 9 处理流程 (B → F)

前端优先 WebSocket 推送状态，断开时降级为 5s 轮询。前端关闭后后端继续执行。

---

### 9.1 阶段 B — 层级摘要

将原文切割为摘要单元，每单元生成一张节点卡。必须覆盖全部切片，不允许空缺，允许降级态。

**切片单元 ID：** `{file_hash前8位}-{start_byte}-{end_byte}`，切割时写入 `slice_units`（含 `raw_text`），不可变。断点续传以 `task_id + slice_id` 在 `node_cards` 中判定。

**标准篇切片（> 5 万字）：**

- 有章节标识：聚合相邻章节，目标 8,000–12,000 字
- 无章节标识：固定字数切片，切割点前后 500 字内寻找段落结束符对齐

**短篇切片（≤ 5 万字）：**

| 全文字数 | 目标切片字数 | 最少单元数 |
|---|---|:---:|
| 5,000–8,000 | 250–400 | 20 |
| 8,001–20,000 | 400–800 | 20 |
| 20,001–50,000 | 800–1,500 | 20 |

搜索窗口缩小为前后 200 字。切片数不足 20 则缩小字数重切。

**节点卡 Schema：**

```
标准卡 (quality = normal):
  event_main    100–200字，核心事件按时序
  char_changes  50–100字，人物状态变化
  stage_end     50–80字，阶段末状态
  char_list     [人物名...]

降级卡 (quality = degraded):
  event_main    100–150字
  其余字段为空串/空数组
```

JSON 解析失败 → 全文填入 `event_main`，标记 `degraded`。降级卡计入 D 阶段总数 M、提供时序参考，但不参与人物归纳、骨架分析、关键转折权重。

**重试策略：**

| 轮次 | 策略 | 落库 |
|---|---|---|
| retry_1 | 附加"严格 JSON 输出"提示 | 四字段齐全 → normal |
| retry_2 | 截断至前 3,000 token，仅要求 event_main | 降级卡 |
| retry_3 | 兜底模型 + 完整切片 | 按实际字段判定 |
| 全部失败 | 生成降级卡，继续下一单元 | degraded |

**下游前置条件：** C/D/E 启动前，所有切片 ID 必须有对应节点卡（含降级），否则拒绝启动。

---

### 9.2 阶段 C — 骨架重构

读取全部标准卡为主输入，降级卡仅 `event_main` 弱参与时序。标准卡为零 → `FAILED`。

**幂等：** 先删旧 `global_constants` + `task_analysis`，再重新生成。

**输出一：全局常数索引 → `global_constants`**

| 字段 | 说明 |
|---|---|
| `char_whitelist` | 高频主要人物 + 别称，格式 `{"name":"张三","aliases":["三哥"]}`（软约束，允许遗漏长尾） |
| `power_keywords` | 境界/能力体系术语 |
| `villain_summary` | 反派名 + 结局一句话，格式 `{"name":str,"ending":str}` |
| `world_settings` | 3–5 条关键设定 |
| `name_blacklist` | 预置排除词库：含"宗/门/城/国/殿"的词、常见称谓、以"人/者/士/客/徒"结尾的词 |

**输出二：骨架分析 → `task_analysis`**

| 列 | 内容 | 字数 |
|---|---|---|
| `style_analysis` | 文风节奏、叙事手法 | 400–800 |
| `story_framework` | 人物网络 + 世界观 + 主线 + 阶段 | 400–800 |
| `char_network` | 主角弧线、配角定位、反派动机 | 自然 |
| `world_settings` | 能力体系、组织结构、关键设定 | 自然 |
| `main_plots` | 2–4 条主线 | 自然 |
| `stage_division` | 4–6 个自然阶段 | 自然 |

---

### 9.3 阶段 D — Beat Sheet 生成

将全书映射为恰好 60 章。后端规则脚本硬约束分配，模型只负责在指定节点卡范围内组织四字段。唯一依据为节点卡总数 M，不依赖原始章节数。

**幂等：** 先删旧 `beat_sheets` 全部记录。

**分配逻辑（后端脚本）：**

关键转折章固定：第 6/12/18/24/30/36/42/48/54/60 章（共 10 个）。

**M ≥ 60 时：** 基准 = M ÷ 60（下取整），余数 R 先按 10 个关键章循环分配，不够再按 1→60 轮转分配。

**M < 60 时：** 每卡至少 1 章，补充 60 − M 章。拆分候选：先 `normal` 且 `event_main` ≥ 150 字 → 按 `seq_order` 均匀抽样拆分 → 标准卡不够则拆降级卡 → 不设单卡拆分上限（低密度由 E 阶段兜底）。

**Beat Sheet 四字段：**

| 字段 | 说明 | 字数 |
|---|---|---|
| `title` | 章节标题 | 10–20 |
| `goal` | 唯一叙事任务 | 20–40 |
| `input_state` | 本章起点 | 30–50 |
| `output_state` | 本章终点 | 30–50 |
| `source_node_card_ids` | 对应节点卡 ID | JSON 数组 |

**一致性校验（纯规则）：** 第 N 章 `input_state` 与第 N−1 章 `output_state` 字符串匹配检查人物矛盾，仅标记 `consistency_flag = true`，不自动修复。

**失败处理：** 单章最多重试 3 次，仍失败写占位记录（`is_placeholder = true`）。占位超过 10 章 → `FAILED`。

---

### 9.4 阶段 E — 逐章扩写

生成第 1–60 章梗概，标记 8–10 个关键转折章（接近 500 字上限）。`word_count` 由后端计算。

短篇系统提示约束：本书为短篇细粒度解构，字数不足时以实际内容为准，无需撑满下限，不得虚构。

**占位 Beat Sheet 处理：** 允许消费，生成后一律 `flagged` + `placeholder_beat`。（占位 > 10 章已在 D 阶段 `FAILED`。）

**分组：** 第 01–30 章 / 第 31–60 章，组间衔接由 Beat Sheet 保证。每组完成更新 `e_group_done`（1/2），断点续传从未完成组起点继续。

**每章注入三类锚点：**

| 锚点 | 内容 |
|---|---|
| Beat Sheet | 本章四字段，全局常数已在系统提示头部 |
| 微观过渡 | 上一章 `output_state`（≤ 50 字）；第 1 章用 `story_framework` |
| 源素材 | 本章节点卡 `content_json`；超安全上限 40% 时只注入 `event_main` |

Prompt 约束：正文必须以 `output_state` 收尾，不得提前或跳过。

**单章校验（纯规则，即时执行）：**

| 检测 | 方法 | 触发 flagged |
|---|---|---|
| 人名 | 分词（优先 jieba，降级为 2–4 字滑动窗口）→ 匹配 `char_whitelist` | 白名单外且不在 `name_blacklist` → `new_character` |
| 字数 | 按 4.2 口径 | 低于异常下限 → `word_count` |

两项均过 → `done`；任一触发 → `flagged`，`is_active = true`，流程继续，不自动重试。

**熔断：** `flagged ≥ 31` → `QUALITY_ERROR`，Worker 正常退出，已生成章节保留。仅此处触发，F 阶段不再检查。

---

### 9.5 阶段 F — 纯文本封装

| 模式 | 触发 | 权限 | 职责 |
|---|---|---|---|
| 运行态 F | Worker 自动执行 | 可回写 | 空章节回填 + 终态判定，不调用模型 |
| 下载态 F | 用户点击下载 | 只读 | 格式清洗 + 组装，不修改任何字段 |

**运行态 F 处理：**

| 情况 | 处理 |
|---|---|
| `is_active` 章节 < 60 | `FAILED` |
| 字数低但 > 0 | 保留，flag 已在 E 阶段标记 |
| 空章节（0 字） | 用节点卡 `event_main` 回填 `"本章主要描述：{event_main}"`，追加 `node_card_fill` |
| 格式问题 | 后端脚本自动修复 |

封装后执行 4.4 终态判定。

---

## 10 输出格式与下载

系统不持久存储输出文件。下载时以下载态 F 按当前 `is_active` 版本即时封装，无副作用。

**文件名：** `{原文件名去.txt}_outline_{YYYYMMDD}.txt`

**输出结构：**

```
原始书名
原始总字数 / 原始章节数
当前总字数 / 当前章节数（60）
────────
风格特征分析
────────
故事框架
────────
人物网络
────────
世界观要点
────────
主线梳理
────────
阶段划分
────────
第01章 [章节标题]
[梗概正文]
────────
第02章 …（共60章）
```

纯文本，无 Markdown。`────────` 分隔。禁止模型自述、流程说明、"本章略过""同上"。字段缺失时输出"（分析未生成）"。原始章节数为 NULL 时输出"无章节标识"。

---

## 11 断点续传

| 阶段 | 粒度 | 依据 | 幂等策略 |
|---|---|---|---|
| B | 切片级 | `node_cards(task_id, slice_id)` | 已有跳过，缺失重生成 |
| C | 阶段级 | `tasks.status` | 先删旧 `global_constants` + `task_analysis` |
| D | 阶段级 | `tasks.status` | 先删旧 `beat_sheets` |
| E | 组级 | `tasks.e_group_done` | 先删重跑组的 `chapter_versions` |
| F | 阶段级 | `tasks.status` | 幂等，可重复 |

---

## 12 人工审核与手动重启

### 12.1 完成展示

任务耗时、原始/输出字数对比、原始/60 章节对比、各阶段模型与 token 消耗、降级卡数量、flagged 章节数量。

### 12.2 版本激活规则

| 场景 | is_active 行为 |
|---|---|
| E 阶段首版 | 显式 `true` |
| 用户触发重生成 | 新版本 `false`，旧版本不变，需主动"采用" |
| 采用某版本 | 该版本 `true`，其余 `false` |
| 回滚至历史版本 | 不新建版本，切换 `is_active` 指向 |

### 12.3 审核流程

单章重生成时读取持久化锚点（Beat Sheet + 上章 `output_state` + 节点卡），生成新版本（`is_active = false`），按 E 阶段同口径执行单章校验。新旧并排展示，用户主动采用。

采用/回滚后系统自动重判终态（不改写 `completed_at`）。所有人工操作写入 `audit_logs`。下载时以下载态 F 即时封装，始终一致。逐本下载，不批量打包。

### 12.4 手动重启

管理员可对 `FAILED` / `OVERLIMIT` / `QUALITY_ERROR` 触发手动重启，原地重跑不新建 `task_id`：

1. `run_no` +1，`status` → `UPLOADED`，清空 `completed_at`，`e_group_done` → 0
2. 删除该 `task_id` 下 `node_cards` / `global_constants` / `task_analysis` / `beat_sheets` / `chapter_versions`
3. `token_logs` 保留全部历史（按 `run_no` 区分），上限仅统计当前轮次
4. 从 B 阶段完整重新执行
5. 写入 `audit_logs`，`action_type = 'manual_restart'`

---

## 13 安全红线

**违反任一条即 P0 事故。**

| # | 红线 | 要求 |
|---|---|---|
| S-01 | 禁止跨书污染 | 每本隔离，每次调用无历史上下文、不共享 prompt、不跨任务缓存 |
| S-02 | 尽量不虚构 | 短篇低密度以低字数完成，不补虚构；节点卡范围收束 + 人工审核保障 |
| S-03 | 禁止带空缺推进 | B 阶段存在无节点卡的切片 → 下游拒绝启动 |
| S-04 | 禁止 Worker 等待用户 | 任何异常不挂起等待 |
| S-05 | 禁止依赖模型保证格式 | 后端必须有 fallback 解析兜底 |
| S-06 | 禁止 F 阶段调用模型 | 仅格式清洗与回填 |

---

## 14 部署约束

- 最小成本云端（轻量云主机或 Serverless），前后端分离，不对外暴露 API
- 发布前确认：脚手架正常 · 模型方案已创建激活 · 余额阈值已配置 · Redis + Worker ≥ 2 · WebSocket 通道正常 · 短篇 + 标准篇各端到端跑通一本

---

## 附录 A 完整 DDL

```sql
CREATE TABLE slice_units (
  id           VARCHAR(64)  PRIMARY KEY,       -- {hash前8位}-{start_byte}-{end_byte}
  file_hash    VARCHAR(64)  NOT NULL,
  start_pos    INT          NOT NULL,
  end_pos      INT          NOT NULL,
  raw_text     LONGTEXT,
  created_at   TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
  updated_at   TIMESTAMP    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
);

CREATE TABLE node_cards (
  id              VARCHAR(36)  PRIMARY KEY,
  slice_id        VARCHAR(64)  NOT NULL,
  task_id         VARCHAR(36)  NOT NULL,
  quality         ENUM('normal','degraded') NOT NULL,
  content_json    JSON,
  seq_order       INT          NOT NULL,
  created_at      TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uk_task_slice (task_id, slice_id)
);

CREATE TABLE tasks (
  id                     VARCHAR(36)  PRIMARY KEY,
  file_hash              VARCHAR(64)  NOT NULL,
  file_name              VARCHAR(512),
  word_count             INT,
  original_chapter_count INT,
  tier                   ENUM('short','standard'),
  model_plan_id          VARCHAR(36),
  run_no                 INT          NOT NULL DEFAULT 1,
  status                 ENUM(
                           'UPLOADED','PROCESSING_B','PROCESSING_C','PROCESSING_D',
                           'PROCESSING_E','PROCESSING_F',
                           'DONE','DONE_DEGRADED','FAILED','OVERLIMIT','QUALITY_ERROR'
                         ) DEFAULT 'UPLOADED',
  e_group_done           INT          DEFAULT 0,
  completed_at           TIMESTAMP    NULL,
  created_at             TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
  updated_at             TIMESTAMP    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
);

CREATE TABLE model_plans (
  id                VARCHAR(36)  PRIMARY KEY,
  plan_name         VARCHAR(128) NOT NULL,
  stage_b_primary   VARCHAR(64),
  stage_b_fallback  VARCHAR(64),
  stage_cd_primary  VARCHAR(64),
  stage_cd_fallback VARCHAR(64),
  stage_e_primary   VARCHAR(64),
  stage_e_fallback  VARCHAR(64),
  is_active         BOOLEAN      DEFAULT TRUE,
  created_at        TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
  updated_at        TIMESTAMP    DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
);

CREATE TABLE task_analysis (
  id              VARCHAR(36)  PRIMARY KEY,
  task_id         VARCHAR(36)  NOT NULL UNIQUE,
  style_analysis  TEXT,
  story_framework TEXT,
  char_network    TEXT,
  world_settings  TEXT,
  main_plots      TEXT,
  stage_division  TEXT,
  created_at      TIMESTAMP    DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE beat_sheets (
  id                    VARCHAR(36)  PRIMARY KEY,
  task_id               VARCHAR(36)  NOT NULL,
  chapter               INT          NOT NULL,
  goal                  VARCHAR(100),
  input_state           VARCHAR(150),
  output_state          VARCHAR(150),
  title                 VARCHAR(60),
  source_node_card_ids  JSON,
  consistency_flag      BOOLEAN      DEFAULT FALSE,
  is_placeholder        BOOLEAN      DEFAULT FALSE,
  created_at            TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uk_task_chapter (task_id, chapter)
);

-- is_active 无默认值，插入必须显式赋值
CREATE TABLE chapter_versions (
  id          VARCHAR(36)  PRIMARY KEY,
  task_id     VARCHAR(36)  NOT NULL,
  chapter     INT          NOT NULL,
  version     INT          NOT NULL DEFAULT 1,
  content     TEXT,
  word_count  INT,
  status      ENUM('pending','done','flagged') DEFAULT 'pending',
  flag_reason JSON         DEFAULT (JSON_ARRAY()),
  is_active   BOOLEAN      NOT NULL,
  created_by  ENUM('auto','manual'),
  created_at  TIMESTAMP    DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uk_task_ch_ver (task_id, chapter, version)
);

CREATE TABLE global_constants (
  id               VARCHAR(36)  PRIMARY KEY,
  task_id          VARCHAR(36)  NOT NULL UNIQUE,
  char_whitelist   JSON,
  power_keywords   JSON,
  villain_summary  JSON,
  world_settings   JSON,
  name_blacklist   JSON,
  created_at       TIMESTAMP    DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE token_logs (
  id                      VARCHAR(36)  PRIMARY KEY,
  task_id                 VARCHAR(36)  NOT NULL,
  run_no                  INT          NOT NULL DEFAULT 1,
  stage                   ENUM('B','C','D','E'),
  model_name              VARCHAR(64),
  estimated_input_tokens  INT,
  estimated_output_tokens INT,
  retry_count             INT          DEFAULT 0,
  is_fallback             BOOLEAN      DEFAULT FALSE,
  request_id              VARCHAR(64),
  is_success              BOOLEAN,
  created_at              TIMESTAMP    DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE audit_logs (
  id           VARCHAR(36)  PRIMARY KEY,
  task_id      VARCHAR(36)  NOT NULL,
  chapter      INT,
  action_type  ENUM('regenerate','adopt','rollback','manual_restart'),
  operator_id  VARCHAR(36)  NOT NULL,
  from_version INT,
  to_version   INT,
  remark       VARCHAR(512),
  created_at   TIMESTAMP    DEFAULT CURRENT_TIMESTAMP
);
```

---

## 附录 B 术语表

| 术语 | 定义 |
|---|---|
| 节点卡 | 切片单元的摘要结果，含标准卡（4 字段齐全）与降级卡（仅 `event_main`） |
| Beat Sheet | 单章结构化描述：`title` / `goal` / `input_state` / `output_state` |
| 关键转折章 | 第 6/12/18/24/30/36/42/48/54/60 章，接近 500 字上限 |
| 熔断 | flagged ≥ 31 章时自动停止整书处理 |
| 运行态 F / 下载态 F | F 阶段两种模式：Worker 内可回写 / 下载时只读封装 |
| `run_no` | 执行轮次，手动重启时递增 |
| `flag_reason` | 章节质量标签数组：`new_character` / `word_count` / `node_card_fill` / `placeholder_beat` |