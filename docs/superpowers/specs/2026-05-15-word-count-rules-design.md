# 字数约束调整 · 单章 1100-2500 / 全本 70k-150k 设计

**日期**:2026-05-15
**状态**:已确认设计,待实现
**分支**:`feature/Inspection`(本特性继续在此分支,不切新分支)

## 1. 背景

当前小说生成系统对字数仅有**单章**维度的硬约束:

- `backend/app/services/validator.py:13-17` 与 `backend/app/worker/stages/stage_e.py:108-110` 各定义一份常量,值域 `[900, 2000]`,target `1100`
- Stage E 在每章生成后做 `is_within_hard_word_count` 检查,越界则用 `_build_length_feedback` 重发 prompt,最多回炉 2 次
- 即使 2 次回炉仍越界,章节正文落库,挂 `word_count` flag
- `word_count` flag 在 `NON_BREAKER_FLAGS` 内,不触发熔断;在 Stage F 终态判定中促成 `DONE_DEGRADED`
- **无全本字数审计**——任务总字数无任何检查

用户要求把字数约束改成:

- **单章 1100-2500 字**(目标 1800)
- **全本 70k-150k 字**(新增维度)

数学夹击:60 章 × 1100 = 66k,落在新全本下限 70k **之下**——所有章节贴下限时全本会越界。这点必须用"全本审计 + 软降级"的机制吸收,不能交给单章硬约束兜底。

## 2. 目标与非目标

### 目标

1. 单章字数硬约束改为 `[1100, 2500]`,目标值 1800,沿用现有 2 次回炉机制。
2. 新增**全本字数审计**:总字数不在 `[70_000, 150_000]` 时,在末章(`chapter == 60`)挂 `novel_too_short` 或 `novel_too_long` flag,经由 `determine_terminal_status` 现有通路降级为 `DONE_DEGRADED`。
3. 与 PRD P1/P2 兼容:全本字数越界**不阻断下载**、**不递归回 Stage E 重生**。
4. 新增的两个 flag 加入 `NON_BREAKER_FLAGS`,**不参与熔断**(累计到 31 不杀任务)。
5. Stage E 和 validator 两侧的字数常量保持双向一致——加测试硬锁。

### 非目标

- **不引入新终态**(`QUALITY_ERROR` / `FAILED` 触发条件不变)。
- **不做按档位(短篇/标准篇)分别的字数阈值**——PRD § 4.2 旧表的分档语义已经废弃,本特性不复活它。
- **不引入"全本字数过短就回 Stage E 重生若干章"** 的递归路径(违反 P2)。
- **不增加数据库 schema / Alembic migration**——全本字数 flag 走现有 `chapter_versions.flag_reason` list 字段。
- **不动 Stage F 的 Backfill 路径**(`word_count == 0` 章节由 `node_card_fill` 路径处理,本特性不替代)。
- **不动前端 / API 契约**——返回字段、状态枚举不变。
- **不做阈值热配置 / 运行时可调**(YAGNI;改源码并重启 worker 即可)。
- **不对历史已完成任务回算**——新阈值只对新任务生效。

## 3. 关键决策路径(已确认)

| 决策点 | 选项 | 已选 |
|---|---|---|
| 全本字数越界处理 | DONE_DEGRADED / FAILED / 预防性拉升 + 标记 | **DONE_DEGRADED**(沿用 P1) |
| 单章目标字数 | 1100(旧) / 1500 / **1800**(中位) / 2000 | **1800** |
| 单章硬窗口 | (用户给定) | **[1100, 2500]** |
| 全本审计窗口 | (用户给定) | **[70_000, 150_000]**(闭区间) |
| 全本字数 flag 持久化 | 新 task 字段 + migration / **挂在末章 flag_reason** / 仅日志 | **挂在末章 flag_reason**(零 migration) |

## 4. 架构

### 4.1 改动面总览

| 文件 | 改动 |
|---|---|
| `backend/app/services/validator.py` | 6 常量替换(章节窗口/目标)+ 新增 `NOVEL_MIN_CHARS` / `NOVEL_MAX_CHARS` 常量 + 新增 `check_novel_word_count` 函数 + `NON_BREAKER_FLAGS` 追加两个 flag |
| `backend/app/worker/stages/stage_e.py` | 3 常量替换(章节窗口/目标),自动套用回炉与反馈机制 |
| `backend/app/worker/stages/stage_f.py` | 新增 Step 3.5:全本字数审计,挂 flag 到末章 |
| `backend/tests/test_validator.py` | 新增 3 个测试函数(锁定常量、新函数边界、flag 在 NON_BREAKER) |
| `backend/tests/test_stage_e.py` | 新增 1 个测试函数(锁定 stage_e 与 validator 双向一致) |
| `backend/tests/test_stage_f.py` | 新增 3 个 `determine_terminal_status` 单测 + 1 个集成测试 |
| `PRD.md` § 4.2 | 加注旧档位表为历史,补全本字数约束小段 |
| `CHANGELOG.md` | 新增 2026-05-15 条目 |

### 4.2 数据流

```
LLM (Stage E chapter_system + user_prompt)
        ↓
content (cleaned)  →  word_count = len(content)
        ↓
is_within_hard_word_count(word_count) [1100, 2500]
   ↓        ↘
  True       False → _build_length_feedback → regen (≤ 2 attempts)
        ↓
chapter_versions: content, word_count, flag_reason (含 word_count 如越界), status

———————————— Stage F 入口 ————————————

Step 2: load active chapter_versions (60 行)
Step 3: backfill 空章 (word_count=0 → "本章主要描述：…" + node_card_fill flag)
Step 3.5 [新增]:
   reload active_chapters (拿到 backfill 后字数)
   total = sum(cv.word_count)
   novel_flags = check_novel_word_count(total)
       ↘ [] : 跳过
       ↘ ["novel_too_short"] / ["novel_too_long"]
   if novel_flags:
       append flags to last_chapter (chapter==60).flag_reason  (in-membership check)
   logger.info("Stage F: novel word-count audit task=… total=N flags=…")
Step 4: 二次 reload(含末章新 flag)
Step 5: determine_terminal_status → DONE / DONE_DEGRADED / FAILED
Step 6: task.status = terminal_status
```

### 4.3 flag-到-终态映射

| 触发条件 | flag 落在 | 来源 stage | 影响终态 | 影响熔断 |
|---|---|---|---|---|
| 单章 word_count ∉ [1100, 2500] | 该章 `flag_reason` | E | → `DONE_DEGRADED` | ❌ |
| 单章 word_count == 0 → Backfill | 该章 `flag_reason` (`node_card_fill`) | F | → `DONE_DEGRADED` | ❌(由 task 现有规则) |
| 全本 total < 70_000 | **末章 `flag_reason`** (`novel_too_short`) | F | → `DONE_DEGRADED` | ❌ |
| 全本 total > 150_000 | **末章 `flag_reason`** (`novel_too_long`) | F | → `DONE_DEGRADED` | ❌ |

## 5. 实现细节

### 5.1 `validator.py` 常量替换与新增

替换(line 13-17):

```python
CHAPTER_TARGET_CHARS = 1800        # was 1100
CHAPTER_HARD_MIN_CHARS = 1100      # was 900
CHAPTER_HARD_MAX_CHARS = 2500      # was 2000
CHAPTER_MIN_CHARS = 1100           # was 900
CHAPTER_MAX_CHARS = 2500           # was 2000
```

新增(放在 `CHAPTER_*` 常量块下方):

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

`NON_BREAKER_FLAGS` 追加:

```python
NON_BREAKER_FLAGS: frozenset[str] = frozenset(
    {
        "new_character",
        "weak_hook",
        "missing_feedback",
        "word_count",
        "novel_too_short",   # ← 新增
        "novel_too_long",    # ← 新增
    }
)
```

### 5.2 `stage_e.py` 常量替换(line 108-110)

```python
_TARGET_CHAPTER_CHARS = 1800       # was 1100
_MIN_CHAPTER_CHARS = 1100          # was 900
_MAX_CHAPTER_CHARS = 2500          # was 2000
```

`_build_length_feedback` 与 `_generate_with_length_regen` 不动 — 它们用 f-string 引用上述常量,无硬编码。

### 5.3 `stage_f.py` Step 3.5 注入

在 `_run_stage_f` Step 3(Backfill)结束后、Step 4(终态判定 reload)开始前插入:

```python
# Step 3.5: Novel-level word count audit (post-backfill, pre-terminal).
# Backfill must run first so any node_card_fill backfills are included
# in the total. Audit flags attach to chapter 60's flag_reason — the
# existing degrade logic in determine_terminal_status will pick them up
# without a schema change.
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

文件顶部 import 区追加:

```python
from app.services.validator import check_novel_word_count
```

### 5.4 PRD § 4.2 同步

在 § 4.2 的"档位字数表"上方加注:

> 注:Stage E 当前不再按档位区分字数阈值,统一采用 1100-2500 单章硬窗口与 70k-150k 全本审计。下表保留作为历史记录。

并在 § 4.2 末尾追加一小段:

```markdown
### 4.2.x 全本字数审计

| 维度 | 阈值 | 越界处理 |
|---|---|---|
| 单章 | 1100-2500 字(目标 1800) | Stage E 回炉 ≤2 次,仍越界则挂 `word_count` flag |
| 全本 | 70,000-150,000 字 | Stage F 在末章挂 `novel_too_short` / `novel_too_long` flag |

全本越界仅触发 `DONE_DEGRADED`,不阻断下载,不参与 31 章熔断。
```

### 5.5 CHANGELOG 条目

```markdown
## 2026-05-15 — 字数约束调整(单章 1100-2500 / 全本 70k-150k)

- 单章硬窗口由 900-2000 收紧/放宽为 **1100-2500**,目标字数由 1100 提升到 **1800**
  (60×1800=108k,稳落 70k-150k 全本窗口中央)。
- Stage F 新增 Step 3.5:全本字数审计,total ∉ [70k, 150k] 时在末章
  `flag_reason` 挂 `novel_too_short` / `novel_too_long`,经现有降级通路触发
  `DONE_DEGRADED`,**不阻断下载**。
- 两个新 flag 加入 `NON_BREAKER_FLAGS`,不参与 31 章熔断。
- 与 PRD P1/P2 兼容,无 schema 变更。
- spec: `docs/superpowers/specs/2026-05-15-word-count-rules-design.md`
```

## 6. 错误处理

| 场景 | 处理 |
|---|---|
| `total_chars` 恰好等于 70_000 / 150_000 | 闭区间,**不触发** flag(`<` 和 `>` 严格) |
| 末章不存在(`chapter == 60` 缺) | `len(chapters) != 60` 路径会让 `determine_terminal_status` 直接返回 `FAILED`,根本不到全本判定;Step 3.5 内部仍保留 `if last_chapter is not None` 兜底,不抛 |
| Stage F 多次执行(任务重启) | `flag not in current` 检查保证 flag 不重复挂入 list |
| Step 3.5 DB 写失败 | 沿用 `_run_stage_f` 外层异常路径,Redis lock 在 finally 释放 |
| 全本审计与 Backfill 次序 | 审计**必须在 Backfill 之后**——Backfill 章节通常 50-200 字,会拉低 total,审计在 Backfill 之前会得到错误的 total |
| `novel_too_short` 和 `novel_too_long` 同时出现 | `check_novel_word_count` 返回 `[only_one_or_empty]`,互斥语义内嵌 |

**不预防**(YAGNI):

- word_count 字段为负数(DB schema `Integer NOT NULL`,生成端 `len()` 不会负)
- 总字数溢出(Python int 无上限)
- 阈值热配置 / 运行时可调
- 阈值改动对历史任务的"回算"

## 7. 测试策略

### 7.1 `tests/test_validator.py` 新增 3 个测试函数(8 条 assert)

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
    from app.services.validator import (
        check_novel_word_count, NOVEL_MIN_CHARS, NOVEL_MAX_CHARS,
    )
    assert check_novel_word_count(NOVEL_MIN_CHARS) == []
    assert check_novel_word_count(NOVEL_MAX_CHARS) == []
    assert check_novel_word_count(NOVEL_MIN_CHARS - 1) == ["novel_too_short"]
    assert check_novel_word_count(NOVEL_MAX_CHARS + 1) == ["novel_too_long"]
    assert check_novel_word_count(108_000) == []


def test_novel_flags_not_in_breaker_set():
    from app.services.validator import NON_BREAKER_FLAGS
    assert "novel_too_short" in NON_BREAKER_FLAGS
    assert "novel_too_long" in NON_BREAKER_FLAGS
```

### 7.2 `tests/test_stage_e.py` 新增 1 个测试函数(3 条 assert)

```python
def test_stage_e_constants_match_validator():
    """Stage E 与 validator 字数常量必须双向一致,锁死同步。"""
    from app.worker.stages import stage_e
    from app.services import validator as v
    assert stage_e._TARGET_CHAPTER_CHARS == v.CHAPTER_TARGET_CHARS
    assert stage_e._MIN_CHAPTER_CHARS == v.CHAPTER_HARD_MIN_CHARS
    assert stage_e._MAX_CHAPTER_CHARS == v.CHAPTER_HARD_MAX_CHARS
```

### 7.3 `tests/test_stage_f.py` 新增 3 个单元 + 1 个集成

单元(直接构造 dict 输入):

```python
def test_terminal_status_novel_too_short_via_last_chapter_flag():
    chapters = [
        {"chapter": i, "flag_reason": [], "word_count": 1100, "status": "active"}
        for i in range(1, 60)
    ] + [
        {"chapter": 60, "flag_reason": ["novel_too_short"], "word_count": 1100, "status": "flagged"},
    ]
    assert determine_terminal_status(chapters, [], []) == "DONE_DEGRADED"

def test_terminal_status_novel_too_long_via_last_chapter_flag():
    chapters = [
        {"chapter": i, "flag_reason": [], "word_count": 2500, "status": "active"}
        for i in range(1, 60)
    ] + [
        {"chapter": 60, "flag_reason": ["novel_too_long"], "word_count": 2500, "status": "flagged"},
    ]
    assert determine_terminal_status(chapters, [], []) == "DONE_DEGRADED"

def test_terminal_status_clean_novel_in_range():
    chapters = [
        {"chapter": i, "flag_reason": [], "word_count": 1800, "status": "active"}
        for i in range(1, 61)
    ]
    assert determine_terminal_status(chapters, [], []) == "DONE"
```

集成(全链路,使用现有 db_session fixture 或建立等价 fixture):

```python
async def test_stage_f_attaches_novel_too_short_to_last_chapter(db_session):
    """66k 总字数任务,Stage F 应把 novel_too_short 挂到 chapter 60。"""
    task = Task(id=uuid.uuid4(), user_id=user.id, status=TaskStatus.PROCESSING_E, ...)
    db_session.add(task)
    chapters = []
    for n in range(1, 61):
        cv = ChapterVersion(
            id=uuid.uuid4(), task_id=task.id, chapter=n,
            content="x" * 1100, word_count=1100,
            is_active=True, status="active", flag_reason=[],
        )
        chapters.append(cv)
        db_session.add(cv)
    await db_session.commit()

    await handle_stage_f(str(task.id))

    cv60 = await db_session.get(ChapterVersion, chapters[-1].id)
    await db_session.refresh(cv60)
    assert "novel_too_short" in (cv60.flag_reason or [])

    task = await db_session.get(Task, task.id)
    await db_session.refresh(task)
    assert task.status == TaskStatus.DONE_DEGRADED
```

(具体 fixture 路径与 user/model_plan 依赖在 plan 阶段对照 `tests/conftest.py` 完成。)

### 7.4 回归测试

`test_validator.py` 和 `test_stage_e.py` 中**任何写死 900 / 2000 / 1100** 的断言需要更新到 1100 / 2500 / 1800。

策略:**改常量前先跑测试留 baseline,改完对比新增 fail**,逐一更新数字常量。绝大多数测试用变量引用,不会受影响。

### 7.5 不做的测试

| 不做 | 理由 |
|---|---|
| 真 LLM 调用产出字数测试 | 昂贵不稳定 |
| 边界穷举(每个整数字数都试) | 4 个边界点 + 1 个中位足够 |
| 性能基线(全本求和 60 个 int) | O(60) μs 级 |
| 阈值热配置测试 | 不支持热配置(§2 非目标) |

### 7.6 人工抽检(实施完成后)

跑 2 本源小说全流水:

1. 短源(< 5 万字):预期 ~108k 输出,不应触发 novel_* flag
2. 长源(> 100 万字):同上预期
3. 抽 5 章字数应稳定在 1500-2200 区间(围绕 target 1800 浮动)
4. 任务终态如为 `DONE` 即视为通过

## 8. 与现有 PRD 原则的关系

| 原则 | 影响 |
|---|---|
| **P1** 覆盖完整 > 质量完美 | **兼容**。全本字数越界仅触发 DONE_DEGRADED,可下载 |
| **P2** 标记而非修正 | **兼容**。Stage F 审计不回 Stage E |
| **P3** Worker 不等待用户 | **无影响**。Step 3.5 是纯 DB 操作,无外部 IO 阻塞 |
| **P4** 生成与清洗解耦 | **无影响**。字数由 len() 算,与 LLM 输出格式无关 |
| **P5** 网络重试 ≠ 业务重试 | **无影响**。Stage F 无 LLM |
| **P6** 能规则就不用模型 | **加强**。新增审计是纯算术,零 LLM 调用 |

## 9. 风险与回滚

### 9.1 风险

| 风险 | 影响 | 缓解 |
|---|---|---|
| LLM 实际生成无法稳定围绕 1800 浮动(可能仍向 1100 塌陷或冲到 2500) | 大量任务被 word_count 标记,DONE_DEGRADED 比例上升 | target=1800 已经基于 60×1800=108k 选定;若实测落点系统性偏低,可在 spec v2 调整 target 或重写 _build_length_feedback 的引导文案 |
| 既有任务在 master 跑过、字数在旧 [900, 2000] 范围但新 [1100, 2500] 范围之外 | 已完成任务不重算,新阈值只对新任务生效。但运维若手动重启已完成任务,可能新跑出 DONE_DEGRADED 而旧版是 DONE | 文档提示 + 不主动回算(§ 2 非目标) |
| 末章 chapter==60 的查找在多版本(version 字段)场景下歧义 | 可能挂错 cv | `is_active == True` 在 Step 2 已过滤,Step 3.5 只在 is_active 集合内 find,与 Step 5 终态判定的 cv 集合一致 |

### 9.2 回滚

**完全回滚:** `git revert <merge_commit>` —— 本特性只动 3 个 py 文件 + 2 个测试文件 + PRD/CHANGELOG,无 schema / migration,回滚零外部影响。

**部分回滚(只回滚字数常量):** 把 6 个常量(validator 3 + stage_e 3)改回旧值,Stage F Step 3.5 保留——这样 LLM 又按 [900, 2000] 走,但 Stage F 仍审计全本。无意义场景,列出为完整性。

## 10. 后续工作(本 spec 不涉及)

- v2:如果 LLM 在新窗口下系统性偏短(< 1500),考虑在 `_build_length_feedback` 加"鼓励扩展到目标 1800"的引导语
- v3:如果用户希望全本字数也走"硬门槛"路径,需要新增终态(例如 `WORD_COUNT_FAIL`),会触及 § 2 的非目标,需要单独 spec
- v4:把 PRD § 4.2 旧档位表(短篇/标准篇 vs. 字数下限)彻底删掉,而不是只加注;时机:确认无任何代码或文档引用旧档位字数后

## 11. 验收

- [ ] `validator.py` 常量值与新 `check_novel_word_count` 函数已加,`NON_BREAKER_FLAGS` 含两个新 flag
- [ ] `stage_e.py` 三常量已替换,与 validator 双向一致
- [ ] `stage_f.py` 含 Step 3.5,审计逻辑在 Backfill 之后、Step 4 reload 之前
- [ ] 8 + 3 + 3 + 1 = 15 条新测试函数 / assertion 全部通过
- [ ] 现有 `pytest tests/` 套件(218 passed baseline)无新增失败
- [ ] PRD § 4.2 已加注 + 新增小段
- [ ] CHANGELOG 已加 2026-05-15 条目
- [ ] 人工抽检 1 本源小说,任务终态 `DONE` 且 5 章抽样字数都在 1500-2200 内 → 方可合并 master
