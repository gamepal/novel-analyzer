# Stage D beat-sheet 字段长度兜底实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在 `parse_beat_sheet_response` 给四个 beat-sheet 字段加长度兜底,截断到对应 `BeatSheet` 列上限(title 60 / goal 100 / input_state 150 / output_state 150),根除 DS-V4-Pro 等啰嗦模型导致的间歇性 `StringDataRightTruncationError` 崩溃。

**Architecture:** 单文件逻辑改动。`stage_d.py` 新增 `_BEAT_FIELD_LIMITS` 常量 + `_bound_beat_field` helper,`parse_beat_sheet_response` 的 JSON 成功分支套用。静默截断 + `logger.warning`。无 schema / migration;镜像 Stage C `parse_global_constants` 自兜底模式。

**Tech Stack:** Python 3.12 / pytest / SQLAlchemy(只读) / 无新依赖

**Spec:** `docs/superpowers/specs/2026-05-15-stage-d-field-bounding-design.md`

**前置条件:**
- 当前分支:`feature/Inspection`(字数特性 PR #2 已开,本特性继续在此分支累积)
- 工作区干净(session 起始 WIP 仍在 `stash@{0}`,**不要 pop**)
- 容器内测试路径:`tests/`(非 `backend/tests/`);api 容器活着,**不要 rebuild docker**(rebuild 会丢 pytest 安装)
- 若 api 容器无 pytest:`docker compose exec api pip install --no-cache-dir pytest pytest-asyncio aiosqlite fakeredis`

---

## File Structure

```
backend/app/worker/stages/stage_d.py    修改:新增 _BEAT_FIELD_LIMITS + _bound_beat_field;parse_beat_sheet_response 套用
backend/tests/test_stage_d.py           追加:2 个测试函数
CHANGELOG.md                            追加:2026-05-15 条目
```

单一职责:`_bound_beat_field` 只做"按列上限截断 + 超限告警";`parse_beat_sheet_response` 仍是 LLM 输出归一化唯一入口,只是成功分支多了 4 次 helper 调用。

---

## Task 1: stage_d.py 字段兜底 + 测试(TDD)

**Files:**
- Modify: `backend/app/worker/stages/stage_d.py`(新增常量+helper;改 `parse_beat_sheet_response` 成功分支)
- Test: `backend/tests/test_stage_d.py`(追加 2 函数)

- [ ] **Step 1: 在 `test_stage_d.py` 末尾追加 2 个失败测试**

打开 `backend/tests/test_stage_d.py`,在文件末尾追加(前面留两行空行,符合 PEP 8):

```python


def test_parse_beat_sheet_bounds_overlong_fields():
    """超长字段按 model String(N) 上限截断;短字段原样。"""
    import json
    from app.worker.stages.stage_d import parse_beat_sheet_response

    raw = json.dumps({
        "title": "标" * 80,          # 80 > 60
        "goal": "目" * 115,          # 115 > 100  ← 复现本次 bug
        "input_state": "入" * 30,    # 30 ≤ 150,原样
        "output_state": "出" * 200,  # 200 > 150
    }, ensure_ascii=False)
    r = parse_beat_sheet_response(raw)

    assert len(r["title"]) == 60
    assert len(r["goal"]) == 100
    assert r["input_state"] == "入" * 30
    assert len(r["output_state"]) == 150
    assert r["is_placeholder"] is False


def test_parse_beat_sheet_at_limit_not_truncated():
    """恰好等于上限不截(闭区间)。"""
    import json
    from app.worker.stages.stage_d import parse_beat_sheet_response

    raw = json.dumps({
        "title": "标" * 60, "goal": "目" * 100,
        "input_state": "入" * 150, "output_state": "出" * 150,
    }, ensure_ascii=False)
    r = parse_beat_sheet_response(raw)
    assert len(r["title"]) == 60
    assert len(r["goal"]) == 100
    assert len(r["input_state"]) == 150
    assert len(r["output_state"]) == 150
```

- [ ] **Step 2: 运行 2 个新测试,验证 `test_parse_beat_sheet_bounds_overlong_fields` 失败**

```powershell
docker compose exec api pytest tests/test_stage_d.py::test_parse_beat_sheet_bounds_overlong_fields tests/test_stage_d.py::test_parse_beat_sheet_at_limit_not_truncated -v
```

预期:
- `test_parse_beat_sheet_bounds_overlong_fields` **FAIL** —— 当前 `parse_beat_sheet_response` 不截断,`len(r["title"])` 会是 80(断言要 60)
- `test_parse_beat_sheet_at_limit_not_truncated` **PASS** —— 边界用例的字段都恰好等于上限,当前无截断也满足(它验证的是"等于上限不截",改动后仍应 PASS)

只要第一个 FAIL 即满足 TDD 的"先看到失败"。如果第一个 PASS,STOP——说明 parse 已被改过或测试构造有误。

- [ ] **Step 3: 在 `stage_d.py` 的 `parse_beat_sheet_response` 定义之前插入常量与 helper**

打开 `backend/app/worker/stages/stage_d.py`。定位 `def parse_beat_sheet_response(raw: str) -> dict:`(约 line 42)。在这一行**之前**插入:

```python
_BEAT_FIELD_LIMITS = {
    "title": 60,
    "goal": 100,
    "input_state": 150,
    "output_state": 150,
}


def _bound_beat_field(name: str, value: str) -> str:
    """Truncate an over-long beat-sheet field to its DB column limit.

    BeatSheet columns are String(N); a verbose LLM (notably DS-V4-Pro)
    can exceed them, which previously crashed the Stage D INSERT with
    StringDataRightTruncationError. Silent truncation keeps the run
    alive (PRD P1 over P2); the warning lets operators spot prompt drift.
    """
    limit = _BEAT_FIELD_LIMITS[name]
    s = value or ""
    if len(s) > limit:
        logger.warning(
            "parse_beat_sheet_response: %s over limit (%d > %d), truncating",
            name, len(s), limit,
        )
        return s[:limit]
    return s


```

(末尾两个空行是与后续 `def parse_beat_sheet_response` 的 PEP 8 间隔。)

注意:`logger` 已在 `stage_d.py` 模块顶部定义(`logger = logging.getLogger(__name__)`),`_bound_beat_field` 直接用即可,无需新增 import。

- [ ] **Step 4: 改 `parse_beat_sheet_response` 的 JSON 成功分支**

在 `parse_beat_sheet_response` 内定位(约 line 60-68):

```python
    try:
        data = json.loads(text)
        return {
            "title": data.get("title", ""),
            "goal": data.get("goal", ""),
            "input_state": data.get("input_state", ""),
            "output_state": data.get("output_state", ""),
            "is_placeholder": False,
        }
```

替换 `return {...}` 为:

```python
    try:
        data = json.loads(text)
        return {
            "title": _bound_beat_field("title", data.get("title", "")),
            "goal": _bound_beat_field("goal", data.get("goal", "")),
            "input_state": _bound_beat_field("input_state", data.get("input_state", "")),
            "output_state": _bound_beat_field("output_state", data.get("output_state", "")),
            "is_placeholder": False,
        }
```

**只改这一处。** 不动 `except (json.JSONDecodeError, AttributeError):` 的 placeholder 分支(它返回空串,无需兜底)。不动文件其他任何函数。

- [ ] **Step 5: 运行 2 个新测试,验证全部通过**

```powershell
docker compose exec api pytest tests/test_stage_d.py::test_parse_beat_sheet_bounds_overlong_fields tests/test_stage_d.py::test_parse_beat_sheet_at_limit_not_truncated -v
```

预期:**2 passed**。若 `test_parse_beat_sheet_bounds_overlong_fields` 仍 fail,读断言差异修代码(不要改测试)。

- [ ] **Step 6: 跑整个 test_stage_d.py 验证无回归**

```powershell
docker compose exec api pytest tests/test_stage_d.py -v
```

预期:全部通过。现有 `parse_beat_sheet_response` 用例(JSON 成功、placeholder、markdown fence)字段都短,bounding 不改其结果。若个别 fail,先读断言——只可能是该用例本身的输入恰好 >上限(可能性极低,因为现有用例字段都很短);若真遇到,STOP 报告,不要盲改。

- [ ] **Step 7: 静态导入检查**

```powershell
docker compose exec api python -c "import app.worker.stages.stage_d; print('stage_d imports OK')"
```

预期:`stage_d imports OK`。若 SyntaxError / IndentationError,核对 Step 3/4 的缩进(`_BEAT_FIELD_LIMITS` 和 `_bound_beat_field` 是模块级,顶格;成功分支 return 在 `try:` 内缩进)。

- [ ] **Step 8: 确认只改 2 个文件**

```powershell
git status --short
```

预期:
```
 M backend/app/worker/stages/stage_d.py
 M backend/tests/test_stage_d.py
```

若有其他文件,STOP 报告。

- [ ] **Step 9: Commit**

```powershell
git add backend/app/worker/stages/stage_d.py backend/tests/test_stage_d.py
git commit -m @'
fix(stage_d): bound beat-sheet fields to BeatSheet String(N) limits

parse_beat_sheet_response now truncates title/goal/input_state/
output_state to 60/100/150/150 via _bound_beat_field, with a warning
log on overflow. Roots out the intermittent
StringDataRightTruncationError that crashed Stage D when a verbose
LLM (DS-V4-Pro) overflowed a column — previously masked by auto-retry
+ LLM nondeterminism. Silent truncate (PRD P1 over P2), no schema
change. Mirrors Stage C parse_global_constants self-bounding.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
'@
```

After commit:
```powershell
git status --short        # nothing
git log --oneline -1      # your commit
git branch --show-current # feature/Inspection
```

---

## Task 2: CHANGELOG + 最终验证

**Files:**
- Modify: `CHANGELOG.md`(顶部新增条目)

- [ ] **Step 1: 读 CHANGELOG.md 顶部结构**

用 Read 工具看 `CHANGELOG.md` 顶部。最新条目在标题 `# 更新日志` 之下。新条目插到最新条目**之上**、标题**之下**。

注意:CHANGELOG.md 已有一条 `## 2026-05-15 — 字数约束调整(...)`(上一个特性留下的)。本条目放在它**之上**(同日期、更近的改动在前)。

- [ ] **Step 2: 插入新条目**

用 Edit 工具,定位现有的 `## 2026-05-15 — 字数约束调整` 行,在它前面插入(即 replace `## 2026-05-15 — 字数约束调整...` 为 `<新条目>\n\n## 2026-05-15 — 字数约束调整...`):

```markdown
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
```

- [ ] **Step 3: 跑本特性 2 个新测试 + 完整套件回归**

```powershell
docker compose exec api pytest tests/test_stage_d.py::test_parse_beat_sheet_bounds_overlong_fields tests/test_stage_d.py::test_parse_beat_sheet_at_limit_not_truncated -v
docker compose exec api pytest tests/ -q 2>&1 | Select-Object -Last 5
```

预期:
- 前者 **2 passed**
- 后者:全套通过,基线 **225 passed, 5 skipped**,**无新增 fail**(本特性新增 2 个 → 227 passed 左右)

若有新 fail,STOP,不要提交 CHANGELOG,先报告。

- [ ] **Step 4: 验收清单人工核对(常量一致性)**

用 Read 工具看 `backend/app/models/beat_sheet.py` 第 23-26 行,确认:
- `goal: Mapped[str] = mapped_column(String(100), ...)` → `_BEAT_FIELD_LIMITS["goal"] == 100` ✓
- `input_state ... String(150)` → `_BEAT_FIELD_LIMITS["input_state"] == 150` ✓
- `output_state ... String(150)` → `_BEAT_FIELD_LIMITS["output_state"] == 150` ✓
- `title ... String(60)` → `_BEAT_FIELD_LIMITS["title"] == 60` ✓

四项全对才继续。任一不符 STOP 报告(说明 model 或 helper 有一方写错)。

- [ ] **Step 5: 确认只改 CHANGELOG.md**

```powershell
git status --short
```

预期:`M CHANGELOG.md`(仅此一项)。

- [ ] **Step 6: Commit**

```powershell
git add CHANGELOG.md
git commit -m @'
docs(changelog): Stage D beat-sheet field-length bounding fix

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
'@
```

- [ ] **Step 7: 最终概览**

```powershell
git log --oneline af8cc86..HEAD
git status --short
git branch --show-current
```

预期:`af8cc86`(spec commit)之后是 Task 1、Task 2 两个 commit;`git status` 空;分支 `feature/Inspection`。

---

## 验收(对应 spec §11)

- [ ] `_BEAT_FIELD_LIMITS` 四值 == `BeatSheet` model `String(N)`(Task 2 Step 4 已核)
- [ ] `_bound_beat_field` 与改后的 `parse_beat_sheet_response` 就位
- [ ] 2 个新测试通过
- [ ] `pytest tests/test_stage_d.py` 全绿无回归
- [ ] 完整 `pytest tests/` 无新增 fail
- [ ] CHANGELOG 已加 2026-05-15 条目
- [ ] (部署后人工)新任务或现有任务续跑,Stage D 推进过原会超限的章节,worker 日志可见 `over limit ... truncating`(若 LLM 确实产出超限)

---

## 风险与回滚提示

- **完全回滚**:`git revert <task1_commit>`(Task 2 仅 CHANGELOG,可选回滚)。单文件逻辑 + 测试,无 schema,零外部影响。
- **若现有用例在 Step 6 意外 fail**:几乎不可能(现有 parse 用例字段都短)。若真发生,大概率是该用例输入字段恰好 >上限,需 STOP 人工判断——不要为了过测试盲目改测试或放宽 limit。
- **`_BEAT_FIELD_LIMITS` 与 model 失同步风险**:靠 Task 2 Step 4 人工核对兜住;与 Stage C `_bound_string_list` 硬编码 limit 同等风险级别,已接受。
