# DS-Pro 策划 / Kimi-K2.6 扩写 限时方案 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 新增一个限时 ModelPlan「Pro 策划 · 限时 DS-Pro / Kimi-K2.6 扩写」(B/CD 主力 `deepseek-v4-pro`,E 主力 `kimi-k2.6`,所有 fallback 走 `moonshot-v1-128k`),并让代码栈识别 `kimi-*` 前缀路由到现有 Moonshot adapter。

**Architecture:** 复用现有架构 —— Kimi K2.6 与 Moonshot 共用 OpenAI 兼容接口、API key、base URL,无需新增 adapter。仅需扩展 `_PROVIDER_MAP`(`adapter.py`)与 `_provider_for_model`(`stage_b.py`)两处 prefix 检测,新增一个幂等 SQL 种子文件插入 ModelPlan 行。回滚靠 `UPDATE ... SET is_active=false` 一条 SQL,代码改动可永久保留。

**Tech Stack:** Python 3.12 / FastAPI / SQLAlchemy / PostgreSQL 16 / `pytest` + `pytest-asyncio` / Docker Compose / Moonshot OpenAI-兼容 API。

**Spec:** `docs/superpowers/specs/2026-05-14-deepseek-v4-pro-all-pro-plan-design.md`(已 amend 至第 1 次修订)

---

## File Structure

**新建**:
- `backend/scripts/seed_model_plans_pro_kimi.sql` — 幂等 INSERT 一行 ModelPlan,延续 `seed_model_plans_deepseek_moonshot.sql` 模式。

**修改**:
- `backend/app/llm/adapter.py:19-24` — `_PROVIDER_MAP` 增 `"kimi": "moonshot"`。
- `backend/app/worker/stages/stage_b.py:44-53` — `_provider_for_model` 增 `kimi` 前缀分支。
- `backend/tests/test_llm_adapter.py` — 增 `test_create_adapter_kimi`。
- `backend/tests/test_llm_providers.py` — 增 `test_provider_for_model_kimi`(测 stage_b 内的 helper)。
- `CHANGELOG.md` — 顶部加新方案上线 + 回滚指令记录。

每个文件职责单一,不跨业务层。Adapter 层与 Stage 层的 prefix 检测虽然代码段重复(项目历史遗留),但拆开测试更清晰,本次不做归一化重构(YAGNI)。

---

## Task 1: Adapter 层识别 `kimi` 前缀

**Files:**
- Test: `backend/tests/test_llm_adapter.py`
- Modify: `backend/app/llm/adapter.py:19-24`

- [ ] **Step 1: 在 `test_llm_adapter.py` 末尾追加失败测试**

打开 `backend/tests/test_llm_adapter.py`,在文件末尾追加(紧贴现有 `test_create_adapter_unknown_raises` 之后):

```python


def test_create_adapter_kimi():
    """Kimi K2 系列(model_id 以 'kimi' 开头)应路由到 MoonshotAdapter —
    Kimi 与 Moonshot 共用 OpenAI 兼容接口、API key、base URL。"""
    from app.llm.adapter import create_adapter
    from app.llm.moonshot import MoonshotAdapter

    adapter = create_adapter(model_name="kimi-k2.6", api_key="test-key")
    assert isinstance(adapter, MoonshotAdapter)
    assert adapter.__class__.__name__ == "MoonshotAdapter"
```

- [ ] **Step 2: 运行该测试,确认失败**

```bash
docker compose exec -T api pytest backend/tests/test_llm_adapter.py::test_create_adapter_kimi -v
```

预期输出包含:`ValueError: Unknown model: kimi-k2.6` 并标记 `FAILED`。

> 注:如果 `docker compose exec -T api pytest ...` 找不到 `backend/`,改用 `docker compose exec -T api pytest tests/test_llm_adapter.py::test_create_adapter_kimi -v`(api 容器 WORKDIR 是 `/app` = `backend/`)。

- [ ] **Step 3: 修改 `backend/app/llm/adapter.py` 的 `_PROVIDER_MAP`**

把 `_PROVIDER_MAP`(第 19–24 行)改成:

```python
_PROVIDER_MAP = {
    "claude":   "anthropic",
    "moonshot": "moonshot",
    "kimi":     "moonshot",
    "gemini":   "gemini",
    "deepseek": "deepseek",
}
```

**注意**:dict 迭代顺序在 Python 3.7+ 保证插入顺序,因此 `kimi` 放在 `moonshot` 之后不会干扰已有匹配。`_detect_provider` 遍历到 `kimi` 前缀时直接返回 `"moonshot"`。

- [ ] **Step 4: 重新运行测试,确认通过**

```bash
docker compose exec -T api pytest tests/test_llm_adapter.py -v
```

预期:全部测试 PASS(包括新加的 `test_create_adapter_kimi` 和原有的 4 个)。

- [ ] **Step 5: 提交**

```bash
git add backend/app/llm/adapter.py backend/tests/test_llm_adapter.py
git commit -m "$(cat <<'EOF'
feat(llm): route kimi-* model prefix to MoonshotAdapter

Kimi K2.6 uses the same OpenAI-compatible endpoint, API key, and base
URL as Moonshot. Adding "kimi" to _PROVIDER_MAP lets new plans reference
kimi-k2.6 without a separate adapter class.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
EOF
)"
```

---

## Task 2: Stage B 的 `_provider_for_model` 同步识别 `kimi`

**Files:**
- Test: `backend/tests/test_llm_providers.py`
- Modify: `backend/app/worker/stages/stage_b.py:44-53`

- [ ] **Step 1: 在 `test_llm_providers.py` 末尾追加失败测试**

```python


def test_provider_for_model_kimi():
    """Stage B / dispatcher 通过 _provider_for_model 决定使用哪个 API
    key。Kimi K2 系列必须解析为 'moonshot',这样 _env_api_key 会取到
    settings.moonshot_api_key。"""
    from app.worker.stages.stage_b import _provider_for_model, _env_api_key
    from app.config import settings

    assert _provider_for_model("kimi-k2.6") == "moonshot"
    # 确认 provider 字符串能在 _env_api_key 中命中 moonshot key 分支
    # —— 不验证 key 真值(测试环境 settings 里可能是空串),只验证不抛错。
    _env_api_key("moonshot")
```

- [ ] **Step 2: 运行该测试,确认失败**

```bash
docker compose exec -T api pytest tests/test_llm_providers.py::test_provider_for_model_kimi -v
```

预期失败,异常信息:`ValueError: No API key for model: kimi-k2.6`。

- [ ] **Step 3: 修改 `backend/app/worker/stages/stage_b.py` 的 `_provider_for_model`**

定位到第 44–53 行(`def _provider_for_model(model_name: str) -> str:`)。把这段:

```python
def _provider_for_model(model_name: str) -> str:
    if model_name.startswith("claude"):
        return "anthropic"
    if model_name.startswith("gemini"):
        return "gemini"
    if model_name.startswith("moonshot"):
        return "moonshot"
    if model_name.startswith("deepseek"):
        return "deepseek"
    raise ValueError(f"No API key for model: {model_name}")
```

改成:

```python
def _provider_for_model(model_name: str) -> str:
    if model_name.startswith("claude"):
        return "anthropic"
    if model_name.startswith("gemini"):
        return "gemini"
    if model_name.startswith("moonshot") or model_name.startswith("kimi"):
        return "moonshot"
    if model_name.startswith("deepseek"):
        return "deepseek"
    raise ValueError(f"No API key for model: {model_name}")
```

- [ ] **Step 4: 重新运行测试**

```bash
docker compose exec -T api pytest tests/test_llm_providers.py -v
```

预期:`test_provider_for_model_kimi` PASS,其他 3 个 adapter 测试也 PASS(未受影响)。

再跑一次 stage_b 相关的存量测试,确保没回归:

```bash
docker compose exec -T api pytest tests/ -k "stage_b or provider or adapter" -v
```

预期全 PASS。

- [ ] **Step 5: 提交**

```bash
git add backend/app/worker/stages/stage_b.py backend/tests/test_llm_providers.py
git commit -m "$(cat <<'EOF'
feat(worker): _provider_for_model recognises kimi-* prefix

Mirror of the adapter.py change so Stage B's per-model API-key
resolution agrees with create_adapter on what provider serves kimi-k2.6
(answer: Moonshot — same endpoint, same key, same base URL).

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
EOF
)"
```

---

## Task 3: SQL 种子文件,幂等插入 ModelPlan 行

**Files:**
- Create: `backend/scripts/seed_model_plans_pro_kimi.sql`

- [ ] **Step 1: 新建 SQL 文件**

创建 `backend/scripts/seed_model_plans_pro_kimi.sql`,内容:

```sql
-- 限时方案:DS-Pro 策划(B + CD)+ Kimi-K2.6 扩写(E)
--
-- 趁 deepseek-v4-pro 75% 折扣窗口期上线。Stage E 故意不用 DS-Pro:
-- token_logs 历史数据显示 DS-V4 在 Stage E 的 900–2000 字硬约束上
-- regen 率达 131% (Pro) / 137% (Flash),远高于 Moonshot 系的 ~6%。
-- 详见 docs/superpowers/specs/2026-05-14-deepseek-v4-pro-all-pro-plan-design.md。
--
-- Fallback 全部走 moonshot-v1-128k —— 已验证稳定的跨厂商兜底。
--
-- 回滚:折扣结束日执行
--   UPDATE model_plans SET is_active=false
--   WHERE plan_name='Pro 策划 · 限时 DS-Pro / Kimi-K2.6 扩写';
--
-- 幂等:WHERE NOT EXISTS 跳过已存在行,可重复执行。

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
    ('Pro 策划 · 限时 DS-Pro / Kimi-K2.6 扩写',
     'deepseek-v4-pro',  'moonshot-v1-128k',
     'deepseek-v4-pro',  'moonshot-v1-128k',
     'kimi-k2.6',        'moonshot-v1-128k')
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

- [ ] **Step 2: 通过 stdin 应用到 dockerized Postgres**

```bash
docker compose exec -T postgres psql -U novel -d novel_analyzer < backend/scripts/seed_model_plans_pro_kimi.sql
```

预期输出:`INSERT 0 1`(首次执行)或 `INSERT 0 0`(重复执行,已存在故跳过)。

- [ ] **Step 3: 验证新行已写入**

```bash
docker compose exec -T postgres psql -U novel -d novel_analyzer -c "SELECT plan_name, stage_b_primary, stage_b_fallback, stage_cd_primary, stage_cd_fallback, stage_e_primary, stage_e_fallback, is_active FROM model_plans WHERE plan_name = 'Pro 策划 · 限时 DS-Pro / Kimi-K2.6 扩写';"
```

预期结果:1 行,所有 6 个 stage 字段值与 Task 3 Step 1 SQL 中的 VALUES 子句完全匹配,`is_active = t`。

- [ ] **Step 4: 重复执行幂等性验证**

再次执行 Step 2 的命令一次。预期输出 `INSERT 0 0` —— `WHERE NOT EXISTS` 阻止了第二次 INSERT,模型方案行未重复。

- [ ] **Step 5: 提交**

```bash
git add backend/scripts/seed_model_plans_pro_kimi.sql
git commit -m "$(cat <<'EOF'
feat(scripts): seed Pro·DS+Kimi limited-time model plan

Adds the limited-time ModelPlan row introduced by the V4-Pro discount
window. Idempotent via WHERE NOT EXISTS so re-applying the SQL is safe.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
EOF
)"
```

---

## Task 4: 重建镜像 + 主力路径冒烟

**Files:** (no source changes — verification only)

- [ ] **Step 1: 重建 api + worker 镜像并热替换**

`Dockerfile` 用的是 `COPY . .`(line 6),代码改动在镜像里;Task 1/2 改了源码,必须重建才能让运行中的容器看到。

```bash
docker compose build api worker
docker compose up -d
```

预期输出包含 `Successfully built ...` + `Container novel-analyzer-api-1 Started` + 5 个 worker 容器 Started。

- [ ] **Step 2: 确认新代码已加载**

```bash
docker compose exec -T api python -c "from app.llm.adapter import _PROVIDER_MAP; print(_PROVIDER_MAP)"
```

预期输出:`{'claude': 'anthropic', 'moonshot': 'moonshot', 'kimi': 'moonshot', 'gemini': 'gemini', 'deepseek': 'deepseek'}`(关键是包含 `'kimi': 'moonshot'`)。

```bash
docker compose exec -T api python -c "from app.worker.stages.stage_b import _provider_for_model; print(_provider_for_model('kimi-k2.6'))"
```

预期输出:`moonshot`。

- [ ] **Step 3: 用一段~5k 字的短篇文本跑端到端**

准备一个 5k 字左右的测试小说(可复用项目里已有的 `uploads/` 下旧测试文件,或从已 `DONE` 任务中找一个文件名,例如:`ls uploads/ | head -5`)。

在浏览器打开 `http://localhost:8080/tasks/new`,上传这个文件,**在模型方案下拉中选择「Pro 策划 · 限时 DS-Pro / Kimi-K2.6 扩写」**,提交。

(无法用浏览器时,可用 `backend/scripts/upload_test.py` 类似脚本,但需要确认 model_plan_id —— 在 Task 3 Step 3 的查询结果里能看到。)

- [ ] **Step 4: 任务跑完后,核对 `token_logs` 模型路由**

```bash
docker compose exec -T postgres psql -U novel -d novel_analyzer -c "SELECT stage, model_name, is_fallback, COUNT(*) FROM token_logs WHERE task_id = (SELECT id FROM tasks ORDER BY created_at DESC LIMIT 1) GROUP BY stage, model_name, is_fallback ORDER BY stage, model_name;"
```

预期:
- Stage `B` 行:`model_name = 'deepseek-v4-pro'`, `is_fallback = f`
- Stage `C` 和 `D` 行:`model_name = 'deepseek-v4-pro'`, `is_fallback = f`
- Stage `E` 行:`model_name = 'kimi-k2.6'`, `is_fallback = f`
- 没有 `is_fallback = t` 的行(本次未触发 fallback)
- 没有 stage 字段缺失或抛出 `ValueError` 的痕迹(`is_success = false` 计数为 0)

如果以上任一项不符,**停在这里排查**,不要继续往下走 —— 通常意味着 prefix 路由没生效(镜像没重建?)或 API key 没配。

---

## Task 5: Fallback 路径冒烟(可选但推荐)

**Files:** (no source changes — verification only)

- [ ] **Step 1: 让 DeepSeek key 临时失效**

```bash
docker compose exec -T postgres psql -U novel -d novel_analyzer -c "UPDATE api_credentials SET api_key = 'sk-invalid-for-smoke-test' WHERE provider = 'deepseek';"
```

(若 `api_credentials` 表里没有 deepseek 行,跳过此步,直接改 `.env` 把 `DEEPSEEK_API_KEY` 设无效值并重启 worker:`docker compose restart worker`。)

- [ ] **Step 2: 再跑一次同一短篇任务,选同一方案**

按 Task 4 Step 3 的方法重新跑一遍。

- [ ] **Step 3: 核对 fallback 已自动切换**

```bash
docker compose exec -T postgres psql -U novel -d novel_analyzer -c "SELECT stage, model_name, is_fallback, COUNT(*) FROM token_logs WHERE task_id = (SELECT id FROM tasks ORDER BY created_at DESC LIMIT 1) GROUP BY stage, model_name, is_fallback ORDER BY stage, model_name;"
```

预期:
- Stage `B` / `C` / `D`:出现 `model_name = 'moonshot-v1-128k'` 且 `is_fallback = t` 的行(DS-Pro 失败后切走)。
- Stage `E`:仍是 `model_name = 'kimi-k2.6'`, `is_fallback = f`(Kimi 本身不受 DS key 失效影响)。
- 任务最终状态应为 `DONE` 或 `DONE_DEGRADED`,而非 `FAILED`。

- [ ] **Step 4: 还原 DeepSeek key**

```bash
docker compose exec -T postgres psql -U novel -d novel_analyzer -c "UPDATE api_credentials SET api_key = '<原 deepseek key>' WHERE provider = 'deepseek';"
```

(或恢复 `.env` 中的 `DEEPSEEK_API_KEY` 并 `docker compose restart worker`。)

- [ ] **Step 5: 验证 key 已恢复**

```bash
docker compose exec -T postgres psql -U novel -d novel_analyzer -c "SELECT provider, LEFT(api_key, 8) || '...' FROM api_credentials WHERE provider = 'deepseek';"
```

预期前缀符合真实 key 格式(如 `sk-xxxx...`),不再是 `sk-inval...`。

---

## Task 6: CHANGELOG 记录

**Files:**
- Modify: `CHANGELOG.md`(顶部插入新版本块)

- [ ] **Step 1: 读取当前 CHANGELOG 顶部版本号**

```bash
head -20 CHANGELOG.md
```

记下当前最新版本号(如 `v0.4.1`),下一版本号为 `v0.4.2`(若 SemVer)或 `v0.5.0`(若按里程碑)。本次为运维方案变更,选 **v0.4.2** 即可。

- [ ] **Step 2: 在 CHANGELOG.md 顶部"---"分隔线之后插入新版本块**

打开 `CHANGELOG.md`,在第 13 行 `---` 之后(也就是第 15 行 `## [v0.4.1] ...` **之前**)插入:

```markdown

## [v0.4.2] — 2026-05-14

主题:**限时方案上线 · DS-V4-Pro 75% 折扣窗口 · Kimi-K2.6 扩写**

### 新增
- **新 ModelPlan `Pro 策划 · 限时 DS-Pro / Kimi-K2.6 扩写`**:Stage B + CD 主力 `deepseek-v4-pro`(吃 75% 折扣),Stage E 主力 `kimi-k2.6`(避开 DS-V4 在 Stage E 长度硬约束上 ~131% 的 regen 税),三段 fallback 统一为 `moonshot-v1-128k`。
- **`kimi-*` 前缀路由**:`app/llm/adapter.py` 的 `_PROVIDER_MAP` 与 `app/worker/stages/stage_b.py` 的 `_provider_for_model` 同步识别 `kimi` 前缀,路由到 Moonshot adapter(同 endpoint、同 key、同 base URL,无需新 adapter 类)。
- **新种子文件 `backend/scripts/seed_model_plans_pro_kimi.sql`**:幂等 INSERT,可重复执行。

### 运维
- **折扣窗口结束时回滚**:执行 `UPDATE model_plans SET is_active=false WHERE plan_name='Pro 策划 · 限时 DS-Pro / Kimi-K2.6 扩写';` 即可下架,代码改动可永久保留(`kimi` 前缀路由对其它未来方案仍有效)。

---
```

注意:既有 v0.4.1 块前后的 `---` 分隔线保留原样,新块仅在中间插入。

- [ ] **Step 3: 提交**

```bash
git add CHANGELOG.md
git commit -m "$(cat <<'EOF'
docs: changelog entry for Pro·DS+Kimi limited-time plan

Records what shipped, the rationale (DS-V4 Stage E regen tax), and the
exact SQL to roll the plan back when the V4-Pro discount window closes.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
EOF
)"
```

---

## 完成判定

全部 Task 完成后,以下条件应同时满足:

1. `git log` 顶部依次有 4 个本次相关 commit(adapter、stage_b、seed、changelog)。Task 4/5 是验证性的,不产生 commit。
2. `docker compose exec -T api pytest tests/ -k "kimi"` 输出至少 2 个 PASS(`test_create_adapter_kimi` + `test_provider_for_model_kimi`),无 FAIL。
3. `model_plans` 表有 `Pro 策划 · 限时 DS-Pro / Kimi-K2.6 扩写` 行,`is_active=t`。
4. 前端 `http://localhost:8080/tasks/new` 模型方案下拉中能选到新方案。
5. 一次 5k 字短篇端到端任务成功完成,`token_logs` 中 Stage B/C/D 模型为 `deepseek-v4-pro`、Stage E 为 `kimi-k2.6`,没有路由报错。

任何一项失败,**停下来排查根因**,不要绕过(尤其不要为了让 pytest 通过而临时改测试用例)。
