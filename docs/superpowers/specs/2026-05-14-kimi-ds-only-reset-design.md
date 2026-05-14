# 出厂重置 · 单一方案(DS-Pro 策划 / Kimi-K2.6 扩写)设计

**日期**:2026-05-14
**状态**:已确认设计,待实现

## 1. 背景

当前 `model_plans` 有 10 个方案(6 active / 4 inactive),被 28 个 task 引用。模型组合杂乱(同时含 Moonshot v1 32k/128k、DeepSeek V4 flash/pro、Kimi K2.6),前端选单选择压力大。用户决定:

- **出厂重置**:清空所有 task 数据、所有 model_plans 行、磁盘上的上传原文件,Redis 任务流也一并清理。`users` / `api_credentials` 等基础设施数据保留。
- **新方案只保留 `deepseek-v4-pro` + `kimi-k2.6` 两个模型的组合**,共 1 行 ModelPlan,is_active=true。所有其它 SKU(moonshot-v1-32k、moonshot-v1-128k、deepseek-v4-flash、claude-*、gemini-*)在新方案中**不出现**。

## 2. 目标与非目标

### 目标

1. 把 DB 恢复到"无任何 task 历史 + 单一模型方案可用"的初始状态。
2. 唯一可用方案为 `DS-Pro 策划 · Kimi-K2.6 扩写`:B/CD 主力 `deepseek-v4-pro`,E 主力 `kimi-k2.6`,fallback 在两者之间互兜底。
3. 重置脚本幂等可重跑(再次执行不会重复 INSERT,也不会因为表已空而报错)。
4. 重置前**强制提示用户做 DB 备份**(`pg_dump`)。

### 非目标

- 不删除 `users` / `api_credentials` 表(用户登录、API key 配置都要保留)。
- 不删除 Alembic 迁移版本表(`alembic_version`)。
- 不改任何 Stage B/C/D/E pipeline 代码或 prompt。
- 不动 `model_plan.is_active` 切换的 UI / API(后端 `update_model_plan` 不增加 `is_active` 字段,YAGNI;若日后需要 deactivate 仍走 SQL)。
- 不解决"用户 session_revoked → 重登录"的副作用(stack 重启 / Redis stream 清理后都需要重登,与本设计无关)。
- 不清理 `audit_logs`(保审计追溯)。

## 3. 关键设计

### 3.1 唯一 ModelPlan 行

| 字段 | 值 |
|---|---|
| `plan_name` | `DS-Pro 策划 · Kimi-K2.6 扩写` |
| `stage_b_primary` | `deepseek-v4-pro` |
| `stage_b_fallback` | `kimi-k2.6` |
| `stage_cd_primary` | `deepseek-v4-pro` |
| `stage_cd_fallback` | `kimi-k2.6` |
| `stage_e_primary` | `kimi-k2.6` |
| `stage_e_fallback` | `deepseek-v4-pro` |
| `is_active` | `true` |

**为什么 Stage E 主力是 Kimi 而非 DS-pro**:历史 `token_logs` 显示 `deepseek-v4-pro` 在 Stage E 的 900–2000 字硬约束上 regen 率 131%,实际 token 成本翻倍且 wall-clock 飙升。同期 `moonshot` 系列 ~6%。Kimi K2.6 是同家族新一代,首周需监控 regen 是否在 Moonshot 水平。

**为什么 Stage E fallback 仍允许 DS-pro**(明知有 regen 税):为了严格满足"只用这两个模型"的约束。Fallback 触发率估计 < 5%(只有 Kimi 限流/宕机时才走),全局期望成本影响 < 6%,可接受。

**为什么 B/CD 主力是 DS-pro 而非 DS-flash**:`deepseek-v4-pro` 当前处于 75% 折扣期(至 2026/05/31 15:59 UTC),折后单价(input cache miss $0.435/M、output $0.87/M)只比 flash 高 ~3×,但 reasoning 强度显著更高。折扣过期后需要手动切换(见 §5 风险)。

### 3.2 重置范围

**清空(按 FK 依赖逆序)**:

| 顺序 | 对象 | 命令 |
|---|---|---|
| 1 | Redis stream `novel:pipeline`(防孤儿消息触发 worker) | `XTRIM novel:pipeline MAXLEN 0` |
| 2 | `token_logs`(无下游) | `TRUNCATE TABLE token_logs;` |
| 3 | `chapter_versions` | `TRUNCATE TABLE chapter_versions;` |
| 4 | `beat_sheets` | `TRUNCATE TABLE beat_sheets;` |
| 5 | `node_cards` | `TRUNCATE TABLE node_cards;` |
| 6 | `global_constants` | `TRUNCATE TABLE global_constants;` |
| 7 | `task_analyses` | `TRUNCATE TABLE task_analyses;` |
| 8 | `tasks` | `TRUNCATE TABLE tasks CASCADE;` (CASCADE 兜底 — 防漏列子表) |
| 9 | `model_plans` | `TRUNCATE TABLE model_plans;` |
| 10 | `slice_units` | `TRUNCATE TABLE slice_units;` |
| 11 | `model_health` | `TRUNCATE TABLE model_health;` |
| 12 | 磁盘上传原文件 | `rm -f /app/uploads/*.txt`(在容器内执行) |

**保留**:`users`、`api_credentials`、`audit_logs`(管理操作审计,保完整性)、`alembic_version`,以及代码、配置、镜像、`.env`。Session 在 Redis 不在 DB,所以 `users` 表不影响登录,但用户会因 Redis stream 清理 / stack 重启而需要重新登录(已知副作用,不在本设计范围)。

`TRUNCATE` 比 `DELETE` 快且原子,且无需 `WHERE 1=1` 规避防护。`TRUNCATE tasks CASCADE` 兜底,即使将来加新的子表也不会漏。

### 3.3 实现产物

| 文件 | 用途 |
|---|---|
| `backend/scripts/factory_reset.sql` | 完成 SQL 部分清理(步骤 2-11) |
| `backend/scripts/factory_reset.sh` | 包装脚本:① 提示用户确认 + 强制 `pg_dump` 备份;② 调用 SQL;③ 清 Redis stream;④ `rm uploads/*.txt`;⑤ 调用 seed |
| `backend/scripts/seed_model_plans_kimi_ds_only.sql` | 幂等 INSERT 唯一新方案 |
| `CHANGELOG.md` | 加 v0.4.3 entry 记录"出厂重置 + 单一方案" |

不写 Python 脚本(继续延续项目 SQL-first 习惯)。Shell 脚本只在 host 端跑,不依赖容器内的非 base 工具。

### 3.4 测试

- **`backend/tests/test_factory_reset_sql.py`**(新):用 `aiosqlite` 起一个内存 DB,跑 migrations + 插入若干测试 row,然后 source `factory_reset.sql`,assert 所有相关表 row count = 0,`users` / `api_credentials` row 数不变。
  - 注:`factory_reset.sh` 的 shell 逻辑不写自动化测试(`pg_dump` / `rm` / `redis-cli` 都是高副作用,集成测试代价过高且收益低);改为手工 review + dry-run。
- 单元测试不打真接口,只验证 SQL 语义 + 表覆盖范围。
- 手工冒烟:执行 `factory_reset.sh` → 验证 `psql ... -c "SELECT COUNT(*) FROM tasks;"` = 0,`model_plans` = 1,前端选单只看到新方案,上传新短篇能跑完。

### 3.5 安全护栏

`factory_reset.sh` 必须满足:

1. **强制确认**:打印警告 + 列出会清空的表 + 引用 task 数 + uploads 文件数,等待用户输入 `RESET` 确认。
2. **强制备份**:`pg_dump` 输出到 `./backups/factory_reset_pre_<UTC-timestamp>.sql.gz`,失败则终止。
3. **顺序断点**:任一步骤失败就停,不继续后续(`set -euo pipefail`)。
4. **idempotent**:第二次执行也能完成(TRUNCATE 对空表无副作用,seed SQL 用 `WHERE NOT EXISTS`)。

## 4. 成本预期(单本 60 章中篇,主力命中)

| 阶段 | 输入 tok | 输出 tok | 主力 | 单价 ¥/M(input/output) | 本段花费 ¥ |
|---|---|---|---|---|---|
| B | 100k | 20k | `deepseek-v4-pro` 折后 | 3.15 / 6.30 | 0.45 |
| CD | 600k | 120k | `deepseek-v4-pro` 折后 | 3.15 / 6.30 | 2.65 |
| E | 380k | 250k | `kimi-k2.6` | 6.50 / 27.00 | 9.22 |
| **合计** | | | | | **~¥12.3 / 任务** |

汇率 ¥7/$。Stage E 占 ~75% 成本。Fallback 触发时,Kimi → DS-pro 在 E 上的 regen 税预计让该任务的 E 段成本 +20-30%,但触发率 < 5% → 全局期望影响 < 6%。

**折扣过期后**(2026-06-01 起):DS-pro 价格回升 4×(input ¥12.6 / output ¥25.2),全任务成本约 ~¥21+。需要回滚开关。

## 5. 风险

- **数据不可逆**:`TRUNCATE` 不能 rollback。`factory_reset.sh` 已经强制 `pg_dump`,但需要用户实际验证备份文件存在且可恢复。
- **Kimi K2.6 在 Stage E 的 regen 率未实测**:估算用 Moonshot ~6%,但 K2.6 是新一代模型行为未知。**首周每日跑 `stage_e_regen_monitor.sql`,> 15% 警报并切换 plan**。
- **Stage E fallback = DS-pro 时的 regen 税**:已知,可接受。监控 `is_fallback=true AND retry_count>0` 的比例,看实际影响。
- **DS 75% 折扣到 2026/05/31**:折扣后单任务成本暴涨,需在日历加 reminder,折扣过期日 deactivate 此方案或重建为 Kimi-only 方案。
- **`kimi-k2.6` ID 漂移风险**:Kimi 有改名习惯,若官方下线该 ID,Stage E 主力直接报错。监控:`model_health` 加 Kimi 的 health check(后续工单)。
- **历史 task 全丢**:用户已确认。备份脚本兜底。

## 6. 实施步骤(给 plan / impl 用)

按依赖顺序:

1. 新建 `backend/scripts/factory_reset.sql`(步骤 2-11 的 SQL)。
2. 新建 `backend/scripts/seed_model_plans_kimi_ds_only.sql`(幂等 INSERT 一行)。
3. 新建 `backend/scripts/factory_reset.sh`(交互式包装:确认 + 备份 + SQL + Redis + rm + seed)。
4. 新建 `backend/tests/test_factory_reset_sql.py`(覆盖 SQL 语义)。
5. 跑测试。
6. 在 dev 环境跑 `factory_reset.sh`,完成端到端冒烟(上传 → 跑任务 → 任务完成)。
7. CHANGELOG 加 v0.4.3 entry。
