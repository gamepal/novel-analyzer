# 更新日志

本文档记录 novel-analyzer 项目各里程碑版本的重要更迭，按时间倒序排列。

格式约定：
- **新增**：新增的功能或模块
- **变更**：对已有行为的修改
- **修复**：缺陷修复
- **重构**：不改变外部行为的内部调整

未来每完成一组重要变更，请在文件顶部追加新版本条目。

---

## 2026-05-16 — 质量评级 70 分档新增开篇与结局要求

- `quality_rubric.md` 70 分档(结构层)新增两条「做到」:
  - **开篇吸引人**:描述清楚故事背景和角色介绍,为主线铺垫留悬念,展现角色魅力。
  - **故事结尾结局完整**:在全本 90% 之后回收前面所有伏笔和悬念,情绪闭环,
    主线彻底收尾,主要角色归宿圆满。
- 同步更新 70 分档「对本系统的意义」:Stage D Beat Sheet 须首章即立背景/角色/
  悬念,并在第 54 章(60 章 × 90%)之后兑现所有未收伏笔、闭合主线与角色归宿。
- frontmatter `version` 1 → 2,`effective` 2026-05-14 → 2026-05-16。
- 单源 rubric 改动经 `quality_rubric.py` 自动注入 Stage B/C/D/E 系统提示词,
  无代码与 schema 变更;`test_quality_rubric_prompts.py` 仍全绿(四档表头不变)。
- 总目标「最终小说质量必须达到 **90 分以上**」维持不变。

## 2026-05-15 — 修复 Stage D beat-sheet 字段超长崩溃

- `parse_beat_sheet_response` 新增 `_bound_beat_field`,把 title/goal/
  input_state/output_state 截断到 `BeatSheet` 列上限(60/100/150/150),
  超限时 `logger.warning` 留痕。
- 根除间歇性 `StringDataRightTruncationError`:啰嗦模型(DS-V4-Pro)
  某章某字段超列宽时,旧逻辑在 `BeatSheet` INSERT 处崩溃,逃逸到
  consumer 安全网 → FAILED + auto-retry,靠 LLM 非确定性偶尔自愈,
  浪费整轮重试。现在与 LLM 啰嗦程度无关地永不触发。
- 静默截断(PRD P1 优先于 P2),无 schema 变更,镜像 Stage C
  `parse_global_constants` 自兜底模式。
- spec: `docs/superpowers/specs/2026-05-15-stage-d-field-bounding-design.md`
- plan: `docs/superpowers/plans/2026-05-15-stage-d-field-bounding.md`

## 2026-05-15 — 字数约束调整(单章 1100-2500 / 全本 70k-150k)

- 单章硬窗口由 900-2000 调整为 **1100-2500**,目标字数由 1100 提升到 **1800**
  (60 × 1800 = 108k,稳落 70k-150k 全本窗口中央)。
- Stage F 新增 Step 3.5:全本字数审计,total ∉ [70k, 150k] 时在末章
  `flag_reason` 挂 `novel_too_short` / `novel_too_long`,经现有降级通路触发
  `DONE_DEGRADED`,**不阻断下载**。
- 两个新 flag 加入 `NON_BREAKER_FLAGS`,不参与 31 章熔断。
- Stage E / validator 字数常量由新增 `test_stage_e_constants_match_validator`
  强制双向锁定。
- 与 PRD P1/P2 兼容,无 schema 变更,可一键 `git revert`。
- spec: `docs/superpowers/specs/2026-05-15-word-count-rules-design.md`
- plan: `docs/superpowers/plans/2026-05-15-word-count-rules.md`

---

## 2026-05-14 — 90 分质量约束 · prompt 注入(部分)

- 新增 `backend/app/prompts/` 单源包,把《小说质量四档评级》(60/70/80/90)
  注入 Stage B/C/D/E 系统提示词。已覆盖 5 处:
  - Stage B 的内联 system(`_STAGE_B_SYSTEM`,新提升为模块级常量)
  - Stage C 的 `_GLOBAL_CONSTANTS_SYSTEM` 与 `_TASK_ANALYSIS_SYSTEM`
  - Stage D 的 `_BEAT_SHEET_SYSTEM`
  - Stage E 的 `_CHAPTER_SYSTEM`(每章必走)
- 每 stage 加一行焦点提示(`STAGE_X_FOCUS`),告诉模型本阶段优先扛哪一档。
- **未完成**:Stage E 的 `_POLISH_SYSTEM` rubric 注入(原 Task 8)被跳过,
  因为 `_POLISH_SYSTEM` 本身属于尚未 commit 的 polish 子系统 WIP
  (含 `detect_ai_flavor` / `polish_chapter` 等)。
  待该 WIP 落地后,需补一次 rubric 注入,模式与 `_CHAPTER_SYSTEM` 完全一致。
- 与 PRD P1/P2 兼容:rubric 是前置自约束,不增加强制门槛,不递归重写。
- 预期 token 增量 +3-5%(单任务 ~48K,polish 注入后预期 +3-6%)。
- spec: `docs/superpowers/specs/2026-05-14-novel-quality-90-design.md`
- plan: `docs/superpowers/plans/2026-05-14-novel-quality-90-prompts.md`

---

## [v0.4.3] — 2026-05-14

主题:**出厂重置 · 单一方案 DS-Pro 策划 + Kimi-K2.6 扩写**

### 新增
- **`backend/scripts/factory_reset.sql`**:按 FK 依赖逆序 TRUNCATE 10 张表(token_logs / chapter_versions / beat_sheets / node_cards / global_constants / task_analyses / tasks / model_plans / slice_units / model_health),保留 users / api_credentials / audit_logs / alembic_version。
- **`backend/scripts/seed_model_plans_kimi_ds_only.sql`**:幂等 INSERT 唯一方案 `DS-Pro 策划 · Kimi-K2.6 扩写`,B/CD 主力 `deepseek-v4-pro`、E 主力 `kimi-k2.6`,两者互兜底。
- **`backend/scripts/factory_reset.sh`**:交互式包装脚本,强制 pg_dump 备份 → 应用 SQL → 清 Redis stream → 删 uploads/*.txt → seed。备份写入 `./backups/factory_reset_pre_<UTC>.sql.gz`。
- **`backend/tests/test_factory_reset_sql.py`**:SQL 语义单测,覆盖 TRUNCATE 表清单 vs 保留表清单。

### 运维
- **执行重置**:`bash backend/scripts/factory_reset.sh`(交互,需输入 RESET 确认)。
- **回滚单一方案**(折扣到期后):`UPDATE model_plans SET is_active=false WHERE plan_name='DS-Pro 策划 · Kimi-K2.6 扩写';`
- **从备份恢复**:`gunzip < backups/factory_reset_pre_<UTC>.sql.gz | docker compose exec -T postgres psql -U novel -d novel_analyzer`

### 风险记录
- Kimi K2.6 在 Stage E 的实际 regen 率未实测,需首周每日跑 `stage_e_regen_monitor.sql` 监控。
- DS 75% 折扣到 2026/05/31 15:59 UTC,过期后单任务成本涨 ~70%。

---

## [v0.4.2] — 2026-05-14

主题：**限时方案上线 · DS-V4-Pro 75% 折扣窗口 · Kimi-K2.6 扩写**

### 新增
- **新 ModelPlan `Pro 策划 · 限时 DS-Pro / Kimi-K2.6 扩写`**:Stage B + CD 主力 `deepseek-v4-pro`(吃 75% 折扣),Stage E 主力 `kimi-k2.6`(避开 DS-V4 在 Stage E 长度硬约束上 ~131% 的 regen 税),三段 fallback 统一为 `moonshot-v1-128k`。
- **`kimi-*` 前缀路由**:`app/llm/adapter.py` 的 `_PROVIDER_MAP` 与 `app/worker/stages/stage_b.py` 的 `_provider_for_model` 同步识别 `kimi` 前缀,路由到 Moonshot adapter(同 endpoint、同 key、同 base URL,无需新 adapter 类)。
- **新种子文件 `backend/scripts/seed_model_plans_pro_kimi.sql`**:幂等 INSERT,可重复执行。

### 运维
- **折扣窗口结束时回滚**:执行 `UPDATE model_plans SET is_active=false WHERE plan_name='Pro 策划 · 限时 DS-Pro / Kimi-K2.6 扩写';` 即可下架,代码改动可永久保留(`kimi` 前缀路由对其它未来方案仍有效)。

---

## [v0.3.0] — 2026-04-29

主题：**多模型路由 · 自动重试 · 单会话登录**

### 新增
- DeepSeek + MoonShot 组合方案接入，模型路由扩展支持 DeepSeek V4 / Kimi 等多家供应商（`backend/app/llm/dispatcher.py`、`deepseek.py`）
- 5 个后台 Worker：`auto_retry`（自动重试）、`failure`（失败归因）、`model_health`（模型健康度采集）、`stalled_sweeper`（僵死任务清理），支撑长时间流水线稳定性
- 模型路由数据：`api_credential` 表 + `model_health` 表，配套 Alembic 迁移与多个 `seed_model_plans*.sql` 种子脚本
- 任务失败原因记录字段（`task_failure_reason` 迁移）
- 单会话登录链路：JWT 加 `sid` claim、`/ws/user` WebSocket 推送会话撤销、前端 `SessionWatcher` 与 401 单飞刷新
- Redis 会话服务（`get_redis` 依赖、`fakeredis` 测试支持）
- 章节手动重生成接口与前端入口

### 变更
- 章节长度窗口统一收敛到 1000–1200 字（同时覆盖标准/精修两档）
- 下载文件名改用 RFC 5987 `filename*` 编码，修复中文文件名乱码
- Nginx 暴露端口由 80 改为 3001，便于局域网访问

### 修复
- Stage C `task_analysis` 截断问题：解析失败时回退抢救部分 JSON
- 章节页字段与后端 schema 对齐（chapter / flag_reason / is_active）
- `new_character` 阈值由 3 调整为 8，降低误判
- Stage E `char_whitelist` 兼容字符串列表与对象列表两种形态
- 中文文件名上传编码（GBK / Latin-1 fallback）
- `passlib` 替换为直接调用 `bcrypt`，规避兼容性问题
- TIMESTAMP WITHOUT TIME ZONE 列统一使用 naive datetime

---

## [v0.2.0] — 2026-04-中旬

主题：**前端重写 · 全中文化 · 文本预处理**

### 新增
- 前端按原型稿重写：暗色主题、富交互 UI、登录 / 仪表盘 / 上传 / 任务详情 / 章节审阅 / 管理员页（用户、模型计划）
- 文本预处理器：编码、BOM、控制字符、标点、空白统一处理
- Stage C 自动识别原文 POV，Stage E 强制第三人称限制视角输出
- Next.js 14 + Docker Compose 全套服务编排（PostgreSQL、Redis、Worker、Nginx）

### 变更
- 前端 UI 文案全面中文化（两轮提交覆盖标签与剩余英文残留）
- 章节审阅链接修复，下载按钮文案调整

### 修复
- 系统级冒烟测试后的多项参数微调
- Stage F `completed_at` 改用 naive datetime
- `role` 字段处理 asyncpg enum 列返回字符串的情况

---

## [v0.1.0] — 2026-04-中旬之前

主题：**项目奠基 · Stage A–F 流水线雏形**

### 新增
- 后端脚手架：FastAPI + 配置加载、异步 SQLAlchemy session 工厂
- 11 张核心表的 ORM 模型 + 枚举定义 + 初始 Alembic 迁移
- LLM Provider 适配层：Kimi / Claude / Gemini
- Stage A–F 六阶段流水线（扫描规划 → 批读摘要 → 骨架 → 60 章规划 → 章节摘要生成 → 格式化落盘）
- Dispatcher 并发控制 + 断点续跑（resume-from-checkpoint）
- Prompt 模板种子文件
- Next.js 前端骨架：登录、仪表盘、新建任务、任务详情页
- Supabase 集成（后续在 v0.2 阶段被自研后端完全替代）
- 设计稿与实现计划文档（`docs/superpowers/specs/`、`docs/superpowers/plans/`）

### 重构
- 从 Supabase Edge Function 架构迁移到自研 FastAPI + Worker，PRD 升级到 v3.0
