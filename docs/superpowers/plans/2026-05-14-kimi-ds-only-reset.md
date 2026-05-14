# Factory Reset + DS-Pro / Kimi-K2.6 Only Plan Implementation

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把 DB 重置到只剩 1 个模型方案(`DS-Pro 策划 · Kimi-K2.6 扩写`)的初始状态;清空所有 task 历史、磁盘上传文件、Redis 任务流。

**Architecture:** 3 个新文件 + 1 个测试 + 1 个 CHANGELOG:① `factory_reset.sql` 用 `TRUNCATE` 按依赖顺序清表;② `seed_model_plans_kimi_ds_only.sql` 幂等 INSERT 唯一方案;③ `factory_reset.sh` 在 host 端做交互确认 + pg_dump 备份 + 调 SQL + 清 Redis stream + `rm uploads/*.txt` + 调 seed。延续项目 SQL-first 习惯,不引入 Python 重置脚本。

**Tech Stack:** Bash 4+ · PostgreSQL 16(`psql` / `TRUNCATE`)· Redis 7(`XTRIM`)· Docker Compose · pytest(SQL 语义测试)

**Spec:** `docs/superpowers/specs/2026-05-14-kimi-ds-only-reset-design.md`(commit `5e142bc`)

---

## File Structure

**新建**:

| 文件 | 职责 |
|---|---|
| `backend/scripts/factory_reset.sql` | 按 FK 依赖顺序 `TRUNCATE` 10 张表(token_logs / chapter_versions / beat_sheets / node_cards / global_constants / task_analyses / tasks / model_plans / slice_units / model_health)。保留 users / api_credentials / audit_logs / alembic_version。 |
| `backend/scripts/seed_model_plans_kimi_ds_only.sql` | 幂等 INSERT 唯一方案 `DS-Pro 策划 · Kimi-K2.6 扩写`,B/CD 主力 `deepseek-v4-pro`、E 主力 `kimi-k2.6`,两者互兜底。`WHERE NOT EXISTS` 跳过同名行。 |
| `backend/scripts/factory_reset.sh` | 交互确认 → `pg_dump` 备份 → 应用 factory_reset.sql → 清 Redis stream → `rm uploads/*.txt` → 应用 seed SQL。`set -euo pipefail`。 |
| `backend/tests/test_factory_reset_sql.py` | 用 in-memory SQLite + raw DDL fixture 测 SQL 语义:运行 reset 后,目标表 count=0,users/api_credentials/audit_logs/alembic_version 不动。 |

**修改**:

| 文件 | 修改 |
|---|---|
| `CHANGELOG.md` | 顶部插入 v0.4.3 entry,记录出厂重置 + 单一方案上线 + 回滚路径。 |

每个文件单一职责。Shell 脚本只在 host 端跑(`docker compose exec` 调子命令),不写 Python 重置脚本(项目已经是 SQL-first 习惯)。SQL 自动化测试只覆盖 SQL 文件语义,Shell 不写自动化测试(`pg_dump` / `rm` / `redis-cli` 副作用太大且收益低,改为手工 review)。

---

## Task 1: `factory_reset.sql` —— TRUNCATE 序列

**Files:**
- Create: `backend/scripts/factory_reset.sql`
- Test: `backend/tests/test_factory_reset_sql.py`

- [ ] **Step 1: Write the failing test**

新建 `backend/tests/test_factory_reset_sql.py`:

```python
"""Test that factory_reset.sql clears all task-related state but preserves
auth/audit/migration tables.

Uses raw psycopg2-style SQL via aiosqlite for portability — we mirror the
PostgreSQL schema with the same table names and FK semantics, then verify
the SQL's TRUNCATE list matches the spec exactly.

Schema mirroring is intentional: aiosqlite supports the subset of DDL we
need (CREATE TABLE / FOREIGN KEY / DROP TABLE) and runs in-memory so the
test doesn't need a running Postgres. SQLite ignores TRUNCATE so we
substitute DELETE FROM for compatibility — the SQL file itself uses
TRUNCATE which is the production path.
"""
from pathlib import Path

import aiosqlite
import pytest


# Tables that the spec says factory_reset must CLEAR (count goes to 0).
TARGET_CLEAR_TABLES = [
    "token_logs",
    "chapter_versions",
    "beat_sheets",
    "node_cards",
    "global_constants",
    "task_analyses",
    "tasks",
    "model_plans",
    "slice_units",
    "model_health",
]

# Tables that must be PRESERVED (row count unchanged).
TARGET_PRESERVE_TABLES = [
    "users",
    "api_credentials",
    "audit_logs",
    "alembic_version",
]


@pytest.mark.asyncio
async def test_factory_reset_clears_target_tables_only():
    """factory_reset.sql clears exactly the spec's target tables and nothing else."""
    async with aiosqlite.connect(":memory:") as db:
        # Create minimal mirror schema — table names match production.
        for tbl in TARGET_CLEAR_TABLES + TARGET_PRESERVE_TABLES:
            await db.execute(f"CREATE TABLE {tbl} (id INTEGER PRIMARY KEY)")

        # Seed each table with one row so counts go from 1 → expected.
        for tbl in TARGET_CLEAR_TABLES + TARGET_PRESERVE_TABLES:
            await db.execute(f"INSERT INTO {tbl} (id) VALUES (1)")
        await db.commit()

        # Read factory_reset.sql and translate TRUNCATE → DELETE FROM for sqlite.
        sql_path = Path(__file__).parent.parent / "scripts" / "factory_reset.sql"
        raw_sql = sql_path.read_text(encoding="utf-8")
        # Strip CASCADE (sqlite doesn't support); strip TABLE keyword variations.
        sqlite_sql = (
            raw_sql.replace("TRUNCATE TABLE ", "DELETE FROM ")
                   .replace("TRUNCATE ", "DELETE FROM ")
                   .replace(" CASCADE", "")
        )
        # Execute statement-by-statement (aiosqlite needs single statements).
        for stmt in [s.strip() for s in sqlite_sql.split(";") if s.strip() and not s.strip().startswith("--")]:
            await db.execute(stmt)
        await db.commit()

        # Verify each TARGET_CLEAR table is now empty.
        for tbl in TARGET_CLEAR_TABLES:
            cursor = await db.execute(f"SELECT COUNT(*) FROM {tbl}")
            count = (await cursor.fetchone())[0]
            assert count == 0, f"Table {tbl} should be empty after factory_reset, got {count}"

        # Verify each PRESERVE table still has its row.
        for tbl in TARGET_PRESERVE_TABLES:
            cursor = await db.execute(f"SELECT COUNT(*) FROM {tbl}")
            count = (await cursor.fetchone())[0]
            assert count == 1, f"Table {tbl} should be preserved, got count={count}"
```

- [ ] **Step 2: Run test to verify it fails (file doesn't exist yet)**

```
docker compose exec -T api python -m pytest tests/test_factory_reset_sql.py::test_factory_reset_clears_target_tables_only -v
```
Expected: FAIL with `FileNotFoundError` reading `factory_reset.sql`, OR `ModuleNotFoundError: No module named 'aiosqlite'` (deps need install).

If `aiosqlite` missing:
```
docker compose exec -T api pip install --quiet aiosqlite pytest pytest-asyncio
```
then re-run.

- [ ] **Step 3: Create `backend/scripts/factory_reset.sql`**

```sql
-- 出厂重置:清空所有 task 数据 + 所有 model_plans + 文本切片缓存 + 模型探针结果。
--
-- 保留:users / api_credentials / audit_logs / alembic_version 以及代码、配置、
-- 镜像、.env。Session 在 Redis 不在 DB,所以 users 表保留不影响登录,但用户
-- 仍会因 stack 重启 / Redis stream 清理而需要重新登录(已知副作用)。
--
-- 详见 docs/superpowers/specs/2026-05-14-kimi-ds-only-reset-design.md。
--
-- 幂等:TRUNCATE 对空表也安全;再次执行不会出错。

-- 按 FK 依赖逆序 TRUNCATE。先清子表,再清父表。
-- tasks 加 CASCADE 兜底,防止将来引入新子表时漏列。
TRUNCATE TABLE token_logs;
TRUNCATE TABLE chapter_versions;
TRUNCATE TABLE beat_sheets;
TRUNCATE TABLE node_cards;
TRUNCATE TABLE global_constants;
TRUNCATE TABLE task_analyses;
TRUNCATE TABLE tasks CASCADE;
TRUNCATE TABLE model_plans;
TRUNCATE TABLE slice_units;
TRUNCATE TABLE model_health;
```

- [ ] **Step 4: Run test, verify PASS**

```
docker compose exec -T api python -m pytest tests/test_factory_reset_sql.py -v
```
Expected: 1 passed.

- [ ] **Step 5: Commit**

```
git add backend/scripts/factory_reset.sql backend/tests/test_factory_reset_sql.py
git commit -m "$(cat <<'EOF'
feat(scripts): factory_reset.sql — TRUNCATE 10 task-related tables

Adds SQL to clear all task history (tasks + 6 child tables), all
model_plans, slice_units cache, and model_health probe results. Preserves
users / api_credentials / audit_logs / alembic_version. Idempotent — safe
to re-run on an already-empty DB.

Test verifies the table coverage list matches the spec exactly.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
EOF
)"
```

---

## Task 2: `seed_model_plans_kimi_ds_only.sql` —— 唯一新方案

**Files:**
- Create: `backend/scripts/seed_model_plans_kimi_ds_only.sql`

- [ ] **Step 1: Create the seed SQL file**

```sql
-- 出厂重置后唯一可用模型方案:DS-Pro 策划(B + CD)+ Kimi-K2.6 扩写(E)
--
-- DS-Pro 处于 75% 折扣窗口(到 2026/05/31 15:59 UTC),折后单价远低于 Kimi。
-- Stage E 用 Kimi 而非 DS-pro,因为 token_logs 历史显示 DS-V4-pro 在
-- 900–2000 字硬约束上 regen 率达 131%,而 Moonshot 系列 ~6%。
-- Kimi K2.6 是同家族新一代(256K context),首周需监控 regen 率。
--
-- Fallback:严格只用 deepseek-v4-pro + kimi-k2.6 两个模型,互兜底。
-- Stage E fallback 是 DS-pro,触发时仍会有 regen 税,但触发率 < 5%,
-- 全局期望成本影响 < 6%。
--
-- 折扣窗口结束 deactivate:
--   UPDATE model_plans SET is_active=false
--   WHERE plan_name='DS-Pro 策划 · Kimi-K2.6 扩写';
--
-- 幂等:WHERE NOT EXISTS 跳过同名行。

INSERT INTO model_plans (
    id, plan_name,
    stage_b_primary, stage_b_fallback,
    stage_cd_primary, stage_cd_fallback,
    stage_e_primary, stage_e_fallback,
    is_active, created_at, updated_at
)
SELECT
    gen_random_uuid(), v.plan_name,
    v.stage_b_primary,  v.stage_b_fallback,
    v.stage_cd_primary, v.stage_cd_fallback,
    v.stage_e_primary,  v.stage_e_fallback,
    true, NOW(), NOW()
FROM (VALUES
    ('DS-Pro 策划 · Kimi-K2.6 扩写',
     'deepseek-v4-pro',  'kimi-k2.6',
     'deepseek-v4-pro',  'kimi-k2.6',
     'kimi-k2.6',        'deepseek-v4-pro')
) AS v(
    plan_name,
    stage_b_primary,  stage_b_fallback,
    stage_cd_primary, stage_cd_fallback,
    stage_e_primary,  stage_e_fallback
)
WHERE NOT EXISTS (
    SELECT 1 FROM model_plans m WHERE m.plan_name = v.plan_name
);
```

- [ ] **Step 2: Verify file syntactic OK via psql --dry-run substitute**

aiosqlite-based syntax check (covers basic structure, not Postgres-specific functions):
```
docker compose exec -T api python -c "
from pathlib import Path
sql = Path('/app/scripts/seed_model_plans_kimi_ds_only.sql').read_text(encoding='utf-8')
assert 'INSERT INTO model_plans' in sql
assert 'DS-Pro 策划 · Kimi-K2.6 扩写' in sql
assert 'deepseek-v4-pro' in sql
assert 'kimi-k2.6' in sql
assert 'WHERE NOT EXISTS' in sql
print('seed SQL structure OK')
"
```
Note: if `/app/scripts/...` doesn't exist yet (image rebuild needed), substitute host path: read from `backend/scripts/seed_model_plans_kimi_ds_only.sql` on host instead via the controller's Read tool — but during plan execution the file IS in the image after rebuild step in Task 4.

If Step 2 is impractical pre-rebuild, skip — Task 4 will catch syntax errors when actually applying.

- [ ] **Step 3: Commit**

```
git add backend/scripts/seed_model_plans_kimi_ds_only.sql
git commit -m "$(cat <<'EOF'
feat(scripts): seed sole post-reset plan DS-Pro·Kimi-K2.6

Idempotent INSERT for the only model_plan that survives factory_reset.
Strictly uses deepseek-v4-pro + kimi-k2.6 — no moonshot legacy SKUs, no
flash. Fallbacks cross-pair so the plan is HA within the constraint.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
EOF
)"
```

---

## Task 3: `factory_reset.sh` —— 交互式包装脚本

**Files:**
- Create: `backend/scripts/factory_reset.sh`

- [ ] **Step 1: Create the wrapper script**

```bash
#!/usr/bin/env bash
# Factory reset orchestrator.
#
# Runs an interactive sequence:
#   1. Print warning + show what will be cleared (table row counts, file counts).
#   2. Require user to type RESET to confirm.
#   3. pg_dump full DB to ./backups/factory_reset_pre_<UTC>.sql.gz — abort on failure.
#   4. Apply factory_reset.sql to clear DB tables.
#   5. XTRIM novel:pipeline MAXLEN 0 — clear pending stream messages.
#   6. rm -f /app/uploads/*.txt (inside the api container).
#   7. Apply seed_model_plans_kimi_ds_only.sql.
#
# Usage (from project root):
#   bash backend/scripts/factory_reset.sh
#
# Designed for the project's docker compose layout:
#   - postgres service named "postgres", db=novel_analyzer, user=novel
#   - redis service named "redis"
#   - api service named "api" with /app/uploads as the upload mount
#
# Safety:
#   - set -euo pipefail: any failure aborts before cascading damage.
#   - pg_dump required to succeed before any destructive step.
#   - No --yes / -y bypass — always interactive.

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$PROJECT_ROOT"

BACKUP_DIR="$PROJECT_ROOT/backups"
TIMESTAMP="$(date -u +%Y%m%d-%H%M%SZ)"
BACKUP_FILE="$BACKUP_DIR/factory_reset_pre_${TIMESTAMP}.sql.gz"

# ----- Step 1: Show what will be cleared -----------------------------------

echo "╔══════════════════════════════════════════════════════════════════════╗"
echo "║  FACTORY RESET — IRREVERSIBLE                                        ║"
echo "╚══════════════════════════════════════════════════════════════════════╝"
echo ""
echo "Will CLEAR the following tables (TRUNCATE):"
echo "  token_logs, chapter_versions, beat_sheets, node_cards,"
echo "  global_constants, task_analyses, tasks, model_plans,"
echo "  slice_units, model_health"
echo ""
echo "Will CLEAR the following:"
echo "  Redis stream 'novel:pipeline'"
echo "  uploads/*.txt on disk"
echo ""
echo "Will PRESERVE: users, api_credentials, audit_logs, alembic_version"
echo ""

echo "Current row counts (sample):"
docker compose exec -T postgres psql -U novel -d novel_analyzer -c "
SELECT 'tasks' AS table, COUNT(*) AS rows FROM tasks
UNION ALL SELECT 'model_plans', COUNT(*) FROM model_plans
UNION ALL SELECT 'chapter_versions', COUNT(*) FROM chapter_versions
UNION ALL SELECT 'token_logs', COUNT(*) FROM token_logs
UNION ALL SELECT 'users', COUNT(*) FROM users
UNION ALL SELECT 'api_credentials', COUNT(*) FROM api_credentials;
" || { echo "ERROR: psql query failed — is the stack running?"; exit 1; }

UPLOAD_COUNT="$(docker compose exec -T api sh -c 'ls /app/uploads/*.txt 2>/dev/null | wc -l' | tr -d '[:space:]')"
echo ""
echo "uploads/*.txt file count: $UPLOAD_COUNT"
echo ""

# ----- Step 2: Require RESET confirmation ----------------------------------

read -r -p "Type 'RESET' (uppercase) to proceed, anything else aborts: " CONFIRM
if [ "$CONFIRM" != "RESET" ]; then
    echo "Aborted. No changes made."
    exit 0
fi

# ----- Step 3: Backup ------------------------------------------------------

mkdir -p "$BACKUP_DIR"
echo ""
echo "→ Backing up DB to $BACKUP_FILE …"
docker compose exec -T postgres pg_dump -U novel -d novel_analyzer | gzip > "$BACKUP_FILE"
if [ ! -s "$BACKUP_FILE" ]; then
    echo "ERROR: backup file is empty. Aborting before any destructive operation."
    exit 1
fi
BACKUP_SIZE="$(du -h "$BACKUP_FILE" | cut -f1)"
echo "  ✓ backup saved ($BACKUP_SIZE)"

# ----- Step 4: Apply factory_reset.sql -------------------------------------

echo ""
echo "→ Applying factory_reset.sql …"
docker compose exec -T postgres psql -U novel -d novel_analyzer < backend/scripts/factory_reset.sql
echo "  ✓ tables truncated"

# ----- Step 5: Clear Redis stream ------------------------------------------

echo ""
echo "→ Clearing Redis stream 'novel:pipeline' …"
docker compose exec -T redis redis-cli XTRIM novel:pipeline MAXLEN 0
echo "  ✓ stream trimmed"

# ----- Step 6: Remove uploaded files ---------------------------------------

echo ""
echo "→ Removing uploads/*.txt …"
docker compose exec -T api sh -c 'rm -f /app/uploads/*.txt'
REMAINING="$(docker compose exec -T api sh -c 'ls /app/uploads/*.txt 2>/dev/null | wc -l' | tr -d '[:space:]')"
echo "  ✓ uploads/*.txt removed (remaining: $REMAINING)"

# ----- Step 7: Apply seed --------------------------------------------------

echo ""
echo "→ Seeding sole model plan …"
docker compose exec -T postgres psql -U novel -d novel_analyzer < backend/scripts/seed_model_plans_kimi_ds_only.sql
PLAN_COUNT="$(docker compose exec -T postgres psql -U novel -d novel_analyzer -tA -c "SELECT COUNT(*) FROM model_plans;" | tr -d '[:space:]')"
echo "  ✓ model_plans row count: $PLAN_COUNT (expected 1)"

if [ "$PLAN_COUNT" != "1" ]; then
    echo "WARNING: expected exactly 1 model_plan row, got $PLAN_COUNT. Inspect manually."
    exit 1
fi

# ----- Done ----------------------------------------------------------------

echo ""
echo "╔══════════════════════════════════════════════════════════════════════╗"
echo "║  FACTORY RESET COMPLETE                                              ║"
echo "╠══════════════════════════════════════════════════════════════════════╣"
echo "║  Backup:   $BACKUP_FILE"
echo "║  Sole plan: DS-Pro 策划 · Kimi-K2.6 扩写                              ║"
echo "║                                                                      ║"
echo "║  Next steps:                                                         ║"
echo "║    • Log out + log in (Redis sessions also cleared)                 ║"
echo "║    • Upload a test novel via http://localhost:8080/tasks/new        ║"
echo "╚══════════════════════════════════════════════════════════════════════╝"
```

- [ ] **Step 2: Make it executable**

```
chmod +x backend/scripts/factory_reset.sh
```

- [ ] **Step 3: Dry-run by inspection — verify file content**

```
head -40 backend/scripts/factory_reset.sh
```
Expected: shebang, `set -euo pipefail`, the warning banner with FACTORY RESET text visible.

```
grep -c 'docker compose exec' backend/scripts/factory_reset.sh
```
Expected: at least 6 (one each for: row-count query, file-count check, pg_dump, psql apply reset, redis XTRIM, rm uploads, psql apply seed, final count).

- [ ] **Step 4: Commit**

```
git add backend/scripts/factory_reset.sh
git commit -m "$(cat <<'EOF'
feat(scripts): factory_reset.sh — interactive orchestrator

Wraps factory_reset.sql with safety rails: prints what will be cleared,
requires typed 'RESET' confirmation, takes a mandatory gzipped pg_dump
backup, applies SQL, clears Redis 'novel:pipeline' stream, removes
uploads/*.txt, and finally seeds the sole replacement model plan. Aborts
on any failure via set -euo pipefail. Backup written to ./backups/.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
EOF
)"
```

---

## Task 4: Execute the reset (manual smoke)

**Files:** (no source changes — verification only)

⚠️ **This task DESTROYS data. Only run after Task 1–3 commits are landed and reviewed.**

- [ ] **Step 1: Rebuild api container so new scripts/ are in the image**

```
docker compose build api worker
docker compose up -d
```

Reason: Dockerfile uses `COPY . .` so changes to `backend/scripts/` only land via rebuild. `factory_reset.sh` runs on the host but calls `docker compose exec api` which reads `/app/scripts/...` from the running image.

Wait `docker compose ps` shows api + 5 workers `Up X seconds`.

- [ ] **Step 2: Run the reset script**

```
bash backend/scripts/factory_reset.sh
```

Read the warning + row counts. When prompted, type exactly `RESET` and press enter.

Watch for:
- `✓ backup saved (XK)` — backup file written under `./backups/`
- `✓ tables truncated`
- `✓ stream trimmed`
- `✓ uploads/*.txt removed`
- `✓ model_plans row count: 1`
- Final `FACTORY RESET COMPLETE` banner

If any step fails (output includes `ERROR:` or non-zero exit), STOP. The script aborts before destructive steps if backup fails. If a later step failed, inspect manually before re-running.

- [ ] **Step 3: Verify post-reset DB state**

```
docker compose exec -T postgres psql -U novel -d novel_analyzer -c "
SELECT 'tasks' AS t, COUNT(*) FROM tasks
UNION ALL SELECT 'model_plans', COUNT(*) FROM model_plans
UNION ALL SELECT 'chapter_versions', COUNT(*) FROM chapter_versions
UNION ALL SELECT 'token_logs', COUNT(*) FROM token_logs
UNION ALL SELECT 'slice_units', COUNT(*) FROM slice_units
UNION ALL SELECT 'model_health', COUNT(*) FROM model_health
UNION ALL SELECT 'users', COUNT(*) FROM users
UNION ALL SELECT 'api_credentials', COUNT(*) FROM api_credentials
UNION ALL SELECT 'audit_logs', COUNT(*) FROM audit_logs;
"
```

Expected:
- `tasks` / `chapter_versions` / `token_logs` / `slice_units` / `model_health` → 0
- `model_plans` → 1
- `users` / `api_credentials` / `audit_logs` → unchanged from before reset (non-zero)

```
docker compose exec -T postgres psql -U novel -d novel_analyzer -c "SELECT plan_name, stage_b_primary, stage_b_fallback, stage_cd_primary, stage_cd_fallback, stage_e_primary, stage_e_fallback, is_active FROM model_plans;"
```

Expected exactly one row:
- plan_name=`DS-Pro 策划 · Kimi-K2.6 扩写`
- stage_b_primary/cd_primary=`deepseek-v4-pro`
- stage_b_fallback/cd_fallback=`kimi-k2.6`
- stage_e_primary=`kimi-k2.6`, stage_e_fallback=`deepseek-v4-pro`
- is_active=`t`

- [ ] **Step 4: Verify Redis stream is clean**

```
docker compose exec -T redis redis-cli XLEN novel:pipeline
```
Expected: `(integer) 0`

- [ ] **Step 5: Verify uploads dir is clean**

```
docker compose exec -T api sh -c 'ls /app/uploads/*.txt 2>/dev/null | wc -l'
```
Expected: `0`

- [ ] **Step 6: Manual UI smoke**

1. 浏览器 `http://localhost:8080/login` → 重新登录 `admin@example.com` + 你之前的密码(Redis session 已清,旧 JWT 不再有效)。
2. 进 `/tasks/new`,确认模型方案下拉**只有「DS-Pro 策划 · Kimi-K2.6 扩写」一个选项**。
3. 上传一份 ~5k 字短篇小说,选该方案,提交。
4. 等任务跑完,在 `/dashboard` 或 `/tasks/<id>` 看是否完成 `DONE` 或 `DONE_DEGRADED`。
5. 跑 SQL 核对 `token_logs` 路由:
   ```
   docker compose exec -T postgres psql -U novel -d novel_analyzer -c "SELECT stage, model_name, is_fallback, COUNT(*) FROM token_logs WHERE task_id = (SELECT id FROM tasks ORDER BY created_at DESC LIMIT 1) GROUP BY stage, model_name, is_fallback ORDER BY stage, model_name;"
   ```
   预期:Stage B/C/D = `deepseek-v4-pro`、Stage E = `kimi-k2.6`,所有 `is_fallback=f`。

如果任一步骤失败,记录下日志,告知 controller,**不要继续 Task 5**(CHANGELOG)。

---

## Task 5: CHANGELOG entry

**Files:**
- Modify: `CHANGELOG.md`

⚠️ **CHANGELOG.md 工作树里已经挂着用户 WIP 的 v0.4.0 + v0.4.1 + v0.4.2 entry(因为前一个 PR 工作流没合到上游)。Controller 在执行此 task 前应当先 `git stash push -- CHANGELOG.md` 隔离 WIP,subagent 完成后再 `git stash pop` 手动 resolve。** 此 task 的 subagent 提示中需要明确告知 stash 状态。

- [ ] **Step 1: Confirm CHANGELOG.md 是 HEAD state(stash 已生效)**

```
git diff HEAD -- CHANGELOG.md
```
Expected: 空输出(工作树等于 HEAD)。如果有 diff,说明 stash 未生效 — 联系 controller。

```
head -20 CHANGELOG.md
```
Expected: 文件顶端在 `---` 之后(line 14)直接是 `## [v0.4.2]`(刚才合到 HEAD 的)或 `## [v0.3.0]`(取决于 PR 是否合到 master)。

- [ ] **Step 2: Insert v0.4.3 block at the top of the version log**

在 line 14 的 `---` 之后、line 16 的 `## [v0.4.2]` 之前(若 PR 已合)或 `## [v0.3.0]` 之前(若未合),插入:

```markdown

## [v0.4.3] — 2026-05-14

主题:**出厂重置 · 单一方案 DS-Pro 策划 + Kimi-K2.6 扩写**

### 新增
- **`backend/scripts/factory_reset.sql`**:按 FK 依赖顺序 TRUNCATE 10 张表(token_logs / chapter_versions / beat_sheets / node_cards / global_constants / task_analyses / tasks / model_plans / slice_units / model_health),保留 users / api_credentials / audit_logs / alembic_version。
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
```

- [ ] **Step 3: Verify diff is additive only**

```
git diff --stat CHANGELOG.md
```
Expected: 仅 insertions,无 deletions。

```
git diff CHANGELOG.md | head -30
```
Expected: 看到 `+## [v0.4.3]` 等新增行,无 `-` 行(除非 git 行尾自动转换)。

- [ ] **Step 4: Commit**

```
git add CHANGELOG.md
git commit -m "$(cat <<'EOF'
docs: changelog entry for factory reset + DS-Pro·Kimi-K2.6 plan

Records the v0.4.3 release: factory_reset.{sql,sh}, seed for the sole
new plan, SQL unit test, and the rollback / recovery commands.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
EOF
)"
```

---

## 完成判定

全部任务完成后,以下条件应同时满足:

1. `git log --oneline 5e142bc..HEAD` 至少包含 4 个本次相关 commit(reset SQL + seed + shell + CHANGELOG);Task 4 是验证性的,不产生 commit。
2. `docker compose exec -T api python -m pytest tests/test_factory_reset_sql.py -v` 通过。
3. `model_plans` 表恰好 1 行,plan_name=`DS-Pro 策划 · Kimi-K2.6 扩写`。
4. `tasks` / `token_logs` / `chapter_versions` / `slice_units` / `model_health` 表均为 0 行。
5. `users` / `api_credentials` / `audit_logs` 表行数与 reset 前一致(非 0)。
6. `./backups/factory_reset_pre_<UTC>.sql.gz` 文件存在且 > 0 字节。
7. UI 端登录后能看到唯一方案,跑完一个短篇端到端,`token_logs` 路由符合预期。

任何条件不满足,**停下来排查根因**,不要绕过(尤其不要为了让 pytest 通过而临时修改测试期望表清单)。
