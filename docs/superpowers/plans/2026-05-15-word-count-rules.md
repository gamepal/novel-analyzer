# 字数约束调整实施计划 · 单章 1100-2500 / 全本 70k-150k

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 把单章字数硬约束从 `[900, 2000]` 收紧为 `[1100, 2500]`(目标 1800),并新增"全本字数 `[70_000, 150_000]`"软审计——越界仅触发 `DONE_DEGRADED`,不阻断下载、不递归回 Stage E、无 schema 变更。

**Architecture:** 改动 3 个 py 文件 + 3 个测试文件 + PRD/CHANGELOG。`validator.py` 替换 6 个章节常量并新增 2 全本常量 + 1 函数;`stage_e.py` 同步 3 个常量;`stage_f.py` 在 Backfill 之后、终态判定之前插入 Step 3.5——把 `novel_too_short`/`novel_too_long` flag 挂到末章(`chapter == 60`),让现有 `determine_terminal_status` 自动降级。

**Tech Stack:** Python 3.12 / pytest / SQLAlchemy(只读) / 无新依赖

**Spec:** `docs/superpowers/specs/2026-05-15-word-count-rules-design.md`

**前置条件:**
- 当前分支:`feature/Inspection`(上一轮 90 分质量特性已合并到该分支,字数约束特性继续在此分支)
- 工作区**应为干净状态**(session 起始 WIP 仍在 `stash@{0}`,**不要 pop**)
- 容器内测试路径:`tests/`(NOT `backend/tests/`),因 Dockerfile `WORKDIR /app + COPY . .`

---

## File Structure

```
backend/app/services/validator.py                    修改:6 常量替换 + 新增 2 常量 + 新增 1 函数 + NON_BREAKER_FLAGS 追加
backend/app/worker/stages/stage_e.py                 修改:3 常量替换
backend/app/worker/stages/stage_f.py                 修改:新增 import + 新增 Step 3.5

backend/tests/test_validator.py                      追加:3 个测试函数(8 条 assert)
backend/tests/test_stage_e.py                        追加:1 个测试函数(3 条 assert)
backend/tests/test_stage_f.py                        追加:3 个测试函数(determine_terminal_status × 3)

PRD.md                                                修改:§4.2 加注 + 末尾新增"全本字数审计"小段
CHANGELOG.md                                          追加:2026-05-15 条目
```

每个文件单一职责:`validator.py` 是阈值与审计纯函数的家;`stage_e.py` 用它检查回炉;`stage_f.py` 用它做终态审计。两侧常量值由 Task 2 的同步测试硬锁。

---

## Task 1: validator.py — 章节常量替换 + 新增全本审计

**Files:**
- Modify: `backend/app/services/validator.py:13-17`(章节常量)
- Modify: `backend/app/services/validator.py` 末尾 `NON_BREAKER_FLAGS` 块
- Test: `backend/tests/test_validator.py`(追加)

- [ ] **Step 1: 在 `test_validator.py` 末尾追加 3 个失败测试**

打开 `backend/tests/test_validator.py`,在文件末尾追加(注意前面留两行空行,符合 PEP 8):

```python


def test_chapter_constants_match_new_window():
    """锁定 1100-2500 / target 1800,防回退。"""
    from app.services import validator as v
    assert v.CHAPTER_TARGET_CHARS == 1800
    assert v.CHAPTER_HARD_MIN_CHARS == 1100
    assert v.CHAPTER_HARD_MAX_CHARS == 2500
    assert v.CHAPTER_MIN_CHARS == v.CHAPTER_HARD_MIN_CHARS
    assert v.CHAPTER_MAX_CHARS == v.CHAPTER_HARD_MAX_CHARS


def test_check_novel_word_count_boundaries():
    """边界值(闭区间)与正向/负向各一例。"""
    from app.services.validator import (
        check_novel_word_count, NOVEL_MIN_CHARS, NOVEL_MAX_CHARS,
    )
    # 边界:恰好等于上下限 → 不 flag
    assert check_novel_word_count(NOVEL_MIN_CHARS) == []
    assert check_novel_word_count(NOVEL_MAX_CHARS) == []
    # 越界一字 → flag
    assert check_novel_word_count(NOVEL_MIN_CHARS - 1) == ["novel_too_short"]
    assert check_novel_word_count(NOVEL_MAX_CHARS + 1) == ["novel_too_long"]
    # 中位
    assert check_novel_word_count(108_000) == []


def test_novel_flags_not_in_breaker_set():
    """novel_* flags 必须在 NON_BREAKER_FLAGS 内,与 spec §2.1 一致。"""
    from app.services.validator import NON_BREAKER_FLAGS
    assert "novel_too_short" in NON_BREAKER_FLAGS
    assert "novel_too_long" in NON_BREAKER_FLAGS
```

- [ ] **Step 2: 运行三条新测试,验证全部失败**

```powershell
docker compose exec api pytest tests/test_validator.py::test_chapter_constants_match_new_window tests/test_validator.py::test_check_novel_word_count_boundaries tests/test_validator.py::test_novel_flags_not_in_breaker_set -v
```

预期:**3 条全部 FAIL**——分别是常量值不对、`check_novel_word_count` AttributeError、flag 不在集合中。如果有任何一条 pass,STOP 并检查是不是常量已经被改过。

- [ ] **Step 3: 替换 `validator.py:13-17` 的 6 个章节常量**

打开 `backend/app/services/validator.py`,定位:

```python
CHAPTER_TARGET_CHARS = 1100
CHAPTER_HARD_MIN_CHARS = 900
CHAPTER_HARD_MAX_CHARS = 2000
CHAPTER_MIN_CHARS = 900
CHAPTER_MAX_CHARS = 2000

CIRCUIT_BREAKER_LIMIT = 31
```

替换为(注意保留 `CIRCUIT_BREAKER_LIMIT` 不动):

```python
CHAPTER_TARGET_CHARS = 1800
CHAPTER_HARD_MIN_CHARS = 1100
CHAPTER_HARD_MAX_CHARS = 2500
CHAPTER_MIN_CHARS = 1100
CHAPTER_MAX_CHARS = 2500

CIRCUIT_BREAKER_LIMIT = 31
```

注释行不动(保留 9-12 行那段"Per-chapter length policy ..."的多行注释)。

- [ ] **Step 4: 在 `CHAPTER_*` 常量块下方、`CIRCUIT_BREAKER_LIMIT` 之前追加全本常量与函数**

在 `CHAPTER_MAX_CHARS = 2500` 这一行之后、`CIRCUIT_BREAKER_LIMIT = 31` 这一行之前插入:

```python

# Novel-level word count audit. Sum of all 60 chapters' word_count
# falls outside [NOVEL_MIN_CHARS, NOVEL_MAX_CHARS] → flag the last
# chapter so determine_terminal_status downgrades to DONE_DEGRADED.
# Lower bound: 60 × CHAPTER_HARD_MIN_CHARS = 66_000 < 70_000 — tasks
# whose chapters all hug the floor will get flagged.
NOVEL_MIN_CHARS = 70_000
NOVEL_MAX_CHARS = 150_000


def check_novel_word_count(total_chars: int) -> list[str]:
    """Return flag list for novel-level word count audit.

    Mirrors check_word_count's contract: empty list = no flag.
    Currently emits at most one of ``novel_too_short`` / ``novel_too_long``.
    """
    if total_chars < NOVEL_MIN_CHARS:
        return ["novel_too_short"]
    if total_chars > NOVEL_MAX_CHARS:
        return ["novel_too_long"]
    return []
```

- [ ] **Step 5: 在 `NON_BREAKER_FLAGS` 集合中追加两个新 flag**

定位现有 `NON_BREAKER_FLAGS` 定义(应在 line 150 附近,文件末尾区域):

```python
NON_BREAKER_FLAGS: frozenset[str] = frozenset(
    {
        "new_character",
        "weak_hook",
        "missing_feedback",
        "word_count",
    }
)
```

修改为:

```python
NON_BREAKER_FLAGS: frozenset[str] = frozenset(
    {
        "new_character",
        "weak_hook",
        "missing_feedback",
        "word_count",
        # Novel-level word count flags — both attached to chapter 60 by
        # Stage F. Same rationale as word_count: total length is a model /
        # genre artifact, not a structural failure. Should not trip the
        # 31-chapter breaker.
        "novel_too_short",
        "novel_too_long",
    }
)
```

- [ ] **Step 6: 跑三条新测试,验证全部通过**

```powershell
docker compose exec api pytest tests/test_validator.py::test_chapter_constants_match_new_window tests/test_validator.py::test_check_novel_word_count_boundaries tests/test_validator.py::test_novel_flags_not_in_breaker_set -v
```

预期:**3 passed**。如果有失败,读错误信息修代码,不要修测试。

- [ ] **Step 7: 跑整个 test_validator.py,验证无回归**

```powershell
docker compose exec api pytest tests/test_validator.py -v
```

预期:所有测试通过(注意:test_validator.py 现有测试用 `CHAPTER_MIN_CHARS - 1` 等符号引用,常量替换后会自动适配)。如果有失败,**先读** failing test 的 assertion——可能是它硬编码了 900/2000 等旧值,需要更新到新值(1100/2500)。这是允许的:**只改数字常量,不改测试意图**。

- [ ] **Step 8: Commit**

```powershell
git add backend/app/services/validator.py backend/tests/test_validator.py
git commit -m @'
feat(validator): chapter window 1100-2500, add novel-level audit

Chapter hard window tightens lower bound (900 -> 1100) and lifts upper
bound (2000 -> 2500), target raised from 1100 to 1800 (window centre).
Novel-level audit adds check_novel_word_count() with [70_000, 150_000]
range; both novel_too_short / novel_too_long flags added to
NON_BREAKER_FLAGS so they degrade tasks but don't trip the 31-chapter
breaker.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
'@
```

---

## Task 2: stage_e.py — 章节常量同步 + 双向一致性测试

**Files:**
- Modify: `backend/app/worker/stages/stage_e.py:108-110`
- Test: `backend/tests/test_stage_e.py`(追加)

- [ ] **Step 1: 在 `test_stage_e.py` 末尾追加失败测试**

打开 `backend/tests/test_stage_e.py`,在末尾追加(两行空行后):

```python


def test_stage_e_constants_match_validator():
    """Stage E 与 validator 字数常量必须双向一致,锁死同步。"""
    from app.worker.stages import stage_e
    from app.services import validator as v
    assert stage_e._TARGET_CHAPTER_CHARS == v.CHAPTER_TARGET_CHARS
    assert stage_e._MIN_CHAPTER_CHARS == v.CHAPTER_HARD_MIN_CHARS
    assert stage_e._MAX_CHAPTER_CHARS == v.CHAPTER_HARD_MAX_CHARS
```

- [ ] **Step 2: 运行新测试,验证失败**

```powershell
docker compose exec api pytest tests/test_stage_e.py::test_stage_e_constants_match_validator -v
```

预期:FAIL。`validator` 已被 Task 1 改为 1800/1100/2500,但 `stage_e` 仍是 1100/900/2000。三条 assert 全部不等。

- [ ] **Step 3: 替换 `stage_e.py:108-110` 的 3 个章节常量**

打开 `backend/app/worker/stages/stage_e.py`,定位 108-110 行附近:

```python
_TARGET_CHAPTER_CHARS = 1100
_MIN_CHAPTER_CHARS = 900
_MAX_CHAPTER_CHARS = 2000
```

替换为:

```python
_TARGET_CHAPTER_CHARS = 1800
_MIN_CHAPTER_CHARS = 1100
_MAX_CHAPTER_CHARS = 2500
```

附近的注释("Single window 900–2000 (target 1100) ...")是历史记录,不动也行;若顺手更新可改为"Single window 1100-2500 (target 1800)"——但**不是 Task 2 的必做项**。

- [ ] **Step 4: 跑新测试,验证通过**

```powershell
docker compose exec api pytest tests/test_stage_e.py::test_stage_e_constants_match_validator -v
```

预期:1 passed。

- [ ] **Step 5: 跑整个 test_stage_e.py 验证回归**

```powershell
docker compose exec api pytest tests/test_stage_e.py -v
```

预期:所有测试通过。若个别用例硬编码 900/2000,按 Task 1 Step 7 的策略调整数字。

- [ ] **Step 6: Commit**

```powershell
git add backend/app/worker/stages/stage_e.py backend/tests/test_stage_e.py
git commit -m @'
feat(stage_e): sync chapter window constants with validator (1100-2500)

Bumps _TARGET_CHAPTER_CHARS to 1800 and window to [1100, 2500] to
match validator. Adds test_stage_e_constants_match_validator to lock
the two sides together — future drift in either direction fails fast
at import time.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
'@
```

---

## Task 3: stage_f.py — 全本字数审计 Step 3.5

**Files:**
- Modify: `backend/app/worker/stages/stage_f.py`(import + Step 3.5 注入)
- Test: `backend/tests/test_stage_f.py`(追加)

- [ ] **Step 1: 在 `test_stage_f.py` 末尾追加 3 个失败测试**

打开 `backend/tests/test_stage_f.py`,在末尾追加(两行空行后):

```python


def test_terminal_status_novel_too_short_via_last_chapter_flag():
    """末章挂 novel_too_short → DONE_DEGRADED(走现有 flag_reason 通路)。"""
    chapters = [
        {"chapter": i, "flag_reason": [], "word_count": 1100, "status": "active"}
        for i in range(1, 60)
    ] + [
        {"chapter": 60, "flag_reason": ["novel_too_short"], "word_count": 1100, "status": "flagged"},
    ]
    assert determine_terminal_status(chapters, [], []) == "DONE_DEGRADED"


def test_terminal_status_novel_too_long_via_last_chapter_flag():
    """末章挂 novel_too_long → DONE_DEGRADED。"""
    chapters = [
        {"chapter": i, "flag_reason": [], "word_count": 2500, "status": "active"}
        for i in range(1, 60)
    ] + [
        {"chapter": 60, "flag_reason": ["novel_too_long"], "word_count": 2500, "status": "flagged"},
    ]
    assert determine_terminal_status(chapters, [], []) == "DONE_DEGRADED"


def test_terminal_status_clean_novel_in_range():
    """每章 1800 字、60 章 = 108k,无任何 flag → DONE。"""
    chapters = [
        {"chapter": i, "flag_reason": [], "word_count": 1800, "status": "active"}
        for i in range(1, 61)
    ]
    assert determine_terminal_status(chapters, [], []) == "DONE"
```

- [ ] **Step 2: 运行 3 条新测试,确认它们 PASS(注意:这些测试不需要 Step 3.5 代码就能通过)**

```powershell
docker compose exec api pytest tests/test_stage_f.py::test_terminal_status_novel_too_short_via_last_chapter_flag tests/test_stage_f.py::test_terminal_status_novel_too_long_via_last_chapter_flag tests/test_stage_f.py::test_terminal_status_clean_novel_in_range -v
```

预期:**3 passed**。这三条测试验证的是 `determine_terminal_status` 已有的行为(`flag_reason` 非空 → DONE_DEGRADED)。Stage F 的 Step 3.5 还没写,但它产出的"末章挂 flag"效果可以提前用 mock dict 表达。

> **TDD 说明**:本任务的"测试先 fail"模式落在 Step 4-5:我们要给 `_run_stage_f` 加 Step 3.5 注入,但 `_run_stage_f` 集成测试代价过高(spec §7 已 explain why 我们 drop 了);所以这一阶段的"测试覆盖"是 Step 1 的 3 条(覆盖 determine_terminal_status 对新 flag 的反应)+ Step 6 的"运行整个套件确认无回归"。Step 3.5 的代码正确性靠 spec §5.3 的固定文本 + Step 7 的人工抽检确认。

- [ ] **Step 3: 在 `stage_f.py` import 区追加新 import**

打开 `backend/app/worker/stages/stage_f.py`,在 import 块末尾(`from app.models.task import Task` 这一行之后)追加:

```python
from app.services.validator import check_novel_word_count
```

- [ ] **Step 4: 在 `_run_stage_f` 内 Step 3(Backfill)结束后、Step 4(reload)之前插入 Step 3.5**

定位 `_run_stage_f` 函数内的 Backfill 循环结束处(应在第 167-168 行附近,即 `logger.info("Stage F: backfilled chapter %d, task=%s", ...)` 之后),以及 `# 4. Reload active chapters, node cards, beat sheets for final determination` 注释之前。

在这两段之间插入下面整段:

```python
    # 3.5. Novel-level word count audit (post-backfill, pre-terminal).
    # Backfill must run first so any node_card_fill backfills are
    # included in the total. Audit flags attach to chapter 60's
    # flag_reason — the existing degrade logic in
    # determine_terminal_status will pick them up without a schema change.
    async with async_session_factory() as session:
        cv_result = await session.execute(
            select(ChapterVersion).where(
                ChapterVersion.task_id == tid,
                ChapterVersion.is_active == True,
            )
        )
        post_backfill_chapters = list(cv_result.scalars().all())

    total_chars = sum(cv.word_count for cv in post_backfill_chapters)
    novel_flags = check_novel_word_count(total_chars)
    if novel_flags:
        last_chapter = next(
            (cv for cv in post_backfill_chapters if cv.chapter == _TOTAL_CHAPTERS),
            None,
        )
        if last_chapter is not None:
            async with async_session_factory() as save_session:
                cv_obj: ChapterVersion = await save_session.get(
                    ChapterVersion, last_chapter.id,
                )
                if cv_obj is not None:
                    current = list(cv_obj.flag_reason or [])
                    for flag in novel_flags:
                        if flag not in current:  # idempotent on Stage F re-runs
                            current.append(flag)
                    cv_obj.flag_reason = current
                    await save_session.commit()

        logger.info(
            "Stage F: novel word-count audit task=%s total=%d flags=%s",
            task_id, total_chars, novel_flags,
        )
```

注意缩进:整段是 `_run_stage_f` 内部代码,**4 个空格缩进**(与 Step 3 的 Backfill 循环同层)。

- [ ] **Step 5: 跑整个 test_stage_f.py 验证无回归**

```powershell
docker compose exec api pytest tests/test_stage_f.py -v
```

预期:所有 11+ 条测试通过(8 条原有 + 3 条新增 = 11 条,具体数量取决于 baseline)。

- [ ] **Step 6: 跑整个测试套件验证全局无回归**

```powershell
docker compose exec api pytest tests/ -q
```

预期:全套通过,无新增 fail。

- [ ] **Step 7: 静态语法检查 Stage F 文件**

```powershell
docker compose exec api python -c "import app.worker.stages.stage_f; print('stage_f imports OK')"
```

预期:`stage_f imports OK`。如果 ImportError,说明 import 行有问题——核对 import 位置和拼写。

- [ ] **Step 8: Commit**

```powershell
git add backend/app/worker/stages/stage_f.py backend/tests/test_stage_f.py
git commit -m @'
feat(stage_f): novel-level word-count audit attaches flag to chapter 60

After Backfill (Step 3) and before terminal reload (Step 4), sum the
active chapters' word_count and call check_novel_word_count. If total
is outside [70_000, 150_000], append novel_too_short / novel_too_long
to chapter 60's flag_reason. determine_terminal_status then degrades
the task to DONE_DEGRADED via its existing flag_reason path — no
schema change. Append is idempotent on Stage F re-runs.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
'@
```

---

## Task 4: PRD § 4.2 同步

**Files:**
- Modify: `PRD.md`(§ 4.2 加注 + 末尾新增小段)

PRD 是文档文件,无测试。这一任务纯文本改动。

- [ ] **Step 1: 在 PRD § 4.2 现有档位字数表的上方加注**

打开 `PRD.md`,定位 § 4.2"处理档位与字数校验(唯一口径)"小节里的字数表(开端是 `| 档位 | 字数范围 | 正常下限 ...`)。在这个表格的上方插入一行注释段落:

```markdown
> **历史注:** Stage E 当前不再按档位区分字数阈值,统一采用 **1100-2500** 单章硬窗口与 **70k-150k** 全本审计。下表保留作为历史记录;具体新口径见本节 4.2.x 小段。
```

- [ ] **Step 2: 在 § 4.2 末尾(关键转折章那条短列表之后)追加"全本字数审计"小段**

定位 § 4.2 的最后几行(`- 关键转折章接近 500 字上限` / `- 空章节(0 字)触发节点卡回填` / `- E 阶段与 F 阶段使用同一套标准` 这些 bullet)之后。在 § 4.3 标题(`### 4.3 去重`)之前,插入:

```markdown

### 4.2.x 当前字数口径(2026-05-15)

| 维度 | 阈值 | 越界处理 |
|---|---|---|
| 单章 | 1100-2500 字(目标 1800) | Stage E 回炉 ≤2 次,仍越界则挂 `word_count` flag |
| 全本 | 70,000-150,000 字 | Stage F 在末章(`chapter == 60`)挂 `novel_too_short` / `novel_too_long` flag |

全本越界仅触发 `DONE_DEGRADED`,**不阻断下载**,**不递归回 Stage E 重生**,**不参与 31 章熔断**(三个 flag `word_count` / `novel_too_short` / `novel_too_long` 都在 `NON_BREAKER_FLAGS` 内)。
```

- [ ] **Step 3: Commit**

```powershell
git add PRD.md
git commit -m @'
docs(prd): annotate §4.2 tier table as historical; add current word-count rules

Adds a "2026-05-15" subsection capturing the actual word-count regime
in code (chapter 1100-2500, novel 70k-150k, both soft-degraded), and
notes that the legacy tier-based table is kept for history only —
Stage E no longer reads tier into its threshold.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
'@
```

---

## Task 5: CHANGELOG + 最终验证

**Files:**
- Modify: `CHANGELOG.md`(顶部新增条目)
- No code changes

- [ ] **Step 1: 在 CHANGELOG.md 顶部插入条目**

打开 `CHANGELOG.md`,Read 文件确认顶部结构(标题 `# 更新日志` 后通常紧跟最近一条 `## YYYY-MM-DD ...`)。在最近一条**之上、标题之下**插入:

```markdown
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
```

- [ ] **Step 2: 跑完整 backend 测试套件,锁定通过基线**

```powershell
docker compose exec api pytest tests/ -q 2>&1 | Select-Object -Last 5
```

预期:全套通过,无新增失败。如果失败,**先看是不是 WIP-injected** 测试(Task 5 阶段不应再有新 fail)。

- [ ] **Step 3: 跑本特性所有新增测试,锁定常量与新函数行为**

```powershell
docker compose exec api pytest `
  tests/test_validator.py::test_chapter_constants_match_new_window `
  tests/test_validator.py::test_check_novel_word_count_boundaries `
  tests/test_validator.py::test_novel_flags_not_in_breaker_set `
  tests/test_stage_e.py::test_stage_e_constants_match_validator `
  tests/test_stage_f.py::test_terminal_status_novel_too_short_via_last_chapter_flag `
  tests/test_stage_f.py::test_terminal_status_novel_too_long_via_last_chapter_flag `
  tests/test_stage_f.py::test_terminal_status_clean_novel_in_range `
  -v
```

预期:**7 passed**,无 fail / skip。这一步是对本特性所有断言做一次集中验证,避免 Task 1-3 任何被覆盖或回滚。

- [ ] **Step 4: smoke — worker 启动正常**

```powershell
docker compose restart worker
Start-Sleep -Seconds 5
docker logs --tail 30 novel-analyzer-worker-1 2>&1 | Select-Object -Last 10
```

预期:看到 `Worker worker-N-... started` 或类似日志,无 `ImportError`、无 `AttributeError`。

- [ ] **Step 5: Commit CHANGELOG**

```powershell
git add CHANGELOG.md
git commit -m @'
docs(changelog): word-count rule adjustment (chapter 1100-2500 / novel 70k-150k)

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>
'@
```

- [ ] **Step 6: 最终概览**

```powershell
git log --oneline f44340a..HEAD
git status --short
```

预期:5 个新 commit(Task 1-5 各一)加上 Task 1 之前的 spec commit `f44340a`。`git status --short` 应为空。

---

## 验收(对应 spec §11)

- [ ] `validator.py` 常量值与新 `check_novel_word_count` 函数已就位,`NON_BREAKER_FLAGS` 含两个新 flag
- [ ] `stage_e.py` 三常量已替换,与 validator 双向一致(由测试硬锁)
- [ ] `stage_f.py` 含 Step 3.5,审计逻辑在 Backfill 之后、Step 4 reload 之前
- [ ] `test_validator.py` 8 条新 assert + `test_stage_e.py` 3 条新 assert + `test_stage_f.py` 3 条新测试全过
- [ ] 现有完整套件无新增失败(218 passed baseline)
- [ ] `PRD.md` § 4.2 已加注 + 新增 4.2.x 小段
- [ ] `CHANGELOG.md` 已加 2026-05-15 条目
- [ ] 人工抽检 1 本源小说,任务终态 `DONE` 且 5 章抽样字数都在 1500-2200 内 → 方可合并

---

## 风险与回滚提示

- **完全回滚**:`git revert <feature-merge-commit>` 或 `git reset --hard f44340a^`(回到本次特性之前)。无 schema / migration,回滚零外部影响。
- **如果 LLM 在新窗口下系统性偏短(章节均落 1100-1300)**:说明 prompt 的"目标 1800"引导力不够。可在 spec v2 调整 `_build_length_feedback` 的引导语,或临时把 target 提升到 2000(60 × 2000 = 120k 仍在全本窗内,且离上限 2500 有 500 字缓冲)。本特性范围不处理这种调优。
- **如果常量两侧失同步**:`test_stage_e_constants_match_validator` 会立刻 fail,CI 拦下。无需运行时检测。
