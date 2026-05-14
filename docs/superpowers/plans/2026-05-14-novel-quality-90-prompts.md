# 90 分质量约束 · prompt 注入实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 在四个 stage 的 system prompt 前注入用户提供的《小说质量四档评级》(60/70/80/90),作为生成时自约束。无评分,无重写,无新终态。

**Architecture:** 新建 `backend/app/prompts/` 包,内含单源 markdown 文件 + Python 加载器 + 四档焦点常量。改动 5 处系统提示词:Stage B 内联 system 字符串、Stage C 的 `_GLOBAL_CONSTANTS_SYSTEM` 与 `_TASK_ANALYSIS_SYSTEM`、Stage D 的 `_BEAT_SHEET_SYSTEM`、Stage E 的 `_CHAPTER_SYSTEM` 与 `_POLISH_SYSTEM`。

**Tech Stack:** Python 3.12 / pytest / SQLAlchemy(只读) / 无新依赖

**Spec:** `docs/superpowers/specs/2026-05-14-novel-quality-90-design.md`

**前置条件:**
- 当前分支:`feature/Inspection`(已基于 `feat/novel-analyzer` 切出)
- 工作区已有未提交改动 14 个,本计划的改动应单独提交,与原工作区改动不混

---

## File Structure

```
backend/app/prompts/                                 (新建包)
├── __init__.py                                       空文件
├── quality_rubric.md                                 单源:四档原文 + 轻规整
├── quality_rubric.py                                 模块加载期读取 .md → QUALITY_RUBRIC
└── stage_focus.py                                    STAGE_B/C/D/E_FOCUS 四常量

backend/app/worker/stages/
├── stage_b.py                                        修改 line 192(内联 system_prompt 前置 rubric)
├── stage_c.py                                        修改 line 220 _GLOBAL_CONSTANTS_SYSTEM、line 236 _TASK_ANALYSIS_SYSTEM
├── stage_d.py                                        修改 _BEAT_SHEET_SYSTEM
└── stage_e.py                                        修改 line 65 _CHAPTER_SYSTEM、line 173 _POLISH_SYSTEM

backend/tests/
└── test_quality_rubric_prompts.py                    新增,9 条断言
```

每个文件单一职责:rubric.md 是内容、quality_rubric.py 是 IO、stage_focus.py 是焦点常量、各 stage 是注入消费者。

---

## Task 1: 建包骨架与四档焦点常量

**Files:**
- Create: `backend/app/prompts/__init__.py`
- Create: `backend/app/prompts/stage_focus.py`
- Test: 暂无(下一任务的测试统一覆盖)

- [ ] **Step 1: 创建空 `__init__.py`**

写入文件 `backend/app/prompts/__init__.py`,**内容为空字符串**(0 字节)。

- [ ] **Step 2: 创建 `stage_focus.py`**

写入文件 `backend/app/prompts/stage_focus.py`,内容如下:

```python
"""Per-stage focus lines for the four-tier quality rubric.

Each constant is one Chinese sentence appended to its stage's system
prompt right after the full rubric. The line tells the model which
tier(s) its stage primarily contributes to, so the rubric's abstract
criteria map onto concrete pipeline responsibilities.
"""
from __future__ import annotations

STAGE_B_FOCUS: str = (
    "你提取的节点卡是 70/80 档的源头——"
    "把人物行为、动机、关键转折准确捕捉,后续 stage 才有「立得起来」的素材。"
)

STAGE_C_FOCUS: str = (
    "你产出的人物档案与世界观决定 80 档(人物棱角、声音指纹、世界观自洽)。"
    "trait 字段必须给每人一个独有的「让人略感不适或意外的一面」,不可雷同。"
)

STAGE_D_FOCUS: str = (
    "你产出的 60 章节拍决定 70 档(因果链、伏笔、节奏)与 80 档(主题埋藏)。"
    "每章 beat 之间必须能用「因为前一章 X,所以本章 Y」串起;"
    "伏笔必须在 ±3 章内有回收节点。"
)

STAGE_E_FOCUS: str = (
    "你产出的正文必须同时扛 60(去 AI 味)、80(细节服务功能)、90(留白/比喻/腔调)。"
    "Stage E 是用户能直接读到的层——前面 stage 的所有铺垫,最终都要在你笔下兑现。"
)
```

- [ ] **Step 3: 提交**

```bash
git add backend/app/prompts/__init__.py backend/app/prompts/stage_focus.py
git commit -m "feat(prompts): add stage_focus constants for 60/70/80/90 rubric

Per-stage focus lines that pin the abstract four-tier criteria onto
each pipeline stage's concrete responsibility. Used by Stage B/C/D/E
when assembling system prompts.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

## Task 2: 写入 `quality_rubric.md`(单源)

**Files:**
- Create: `backend/app/prompts/quality_rubric.md`

- [ ] **Step 1: 写文件**

写入文件 `backend/app/prompts/quality_rubric.md`,内容完整如下:

````markdown
---
title: 小说质量四档评级
version: 1
effective: 2026-05-14
---

# 总目标

最终小说质量必须达到 **90 分以上**。下列四档逐级累加,下一级默认包含上一级全部要求。

---

## 60 分 · 去 AI 味 | 文字层

**目标:**让人看不出是 AI 写的。

**做到:**

- 对话像真人——有停顿、有情绪、有潜台词,不是两个人互相解释设定。
- 描写追求准确而非华丽,一段写完再问自己「这句话能不能换更普通的说法」。
- 叙事腔调全文统一,不在网文腔、散文腔、说明书腔之间反复横跳。

**避免:**

- 说明文衔接词:「首先」「其次」「总而言之」「综上所述」。
- AI 高频句式:「不仅……而且」「仿佛……一般」「犹如……一样」「无不……」「令人……」。
- 形容词三连堆叠(如「璀璨夺目又神秘莫测的」)。
- 用「她明白了」「他意识到」直接告诉读者人物心理,应通过动作和反应呈现。

**对本系统的意义:**这是 Stage E 正文的最低及格线。每章生成时主动避开上述句式与堆叠,叙事腔调全本统一。

---

## 70 分 · 故事立得起来 | 结构层

**目标:**读完能讲清「谁,想要什么,遇到什么,做了什么,结果如何」。

**做到:**

- 因果链完整:每一个重要事件都由前文推出,不靠巧合驱动。
- 主角有明确动机,行为符合其性格与处境,不为推进剧情降智或开挂。
- 伏笔有回收,至少 90% 在关键处兑现;新引入的设定为后续服务,不是装饰。
- 节奏有起伏:紧张段落后留喘息,平淡铺垫后必有推动;不允许通篇平铺或通篇高潮。
- 篇幅分配合理:开端、发展、高潮、收尾的字数比例均衡,不头重脚轻。

**对本系统的意义:**Stage D 节拍编排的硬约束。60 章 Beat Sheet 必须能逐章串起因果链,伏笔在 ±3 章内回收。

---

## 80 分 · 人物有血肉,主题有重量 | 内涵层

**目标:**故事有「灵魂」,读者会停下来想一想。

**做到:**

- 主角拥有欲望、矛盾、弱点、局限,至少做出一次违背自身利益但符合性格的选择。
- 配角不只递信息、造冲突或衬托主角,每人有自己的立场与色彩。
- 所有角色拥有独立的声音指纹与性格棱角,用词习惯、句式长短、回避的话题、开口的时机各不相同;性格的「棱角」指角色有让人略感不适或意外的一面。
- 主题藏在选择与代价中,不通过角色台词直接喊出。
- 细节服务功能:每一个被写下的物件、动作、停顿都对应人物、情绪或剧情之一,不为凑字数。
- 世界观自洽:设定前后一致,人物行为契合其所处环境与过往经历。
- 风格与内容匹配:紧张段落短促,回忆/抒情段落舒缓,节奏成为表达的一部分。

**对本系统的意义:**Stage C 全局常量与 Stage D 节拍编排的核心目标。每个角色的 trait 字段必须给出独有「棱角」,不可雷同。

---

## 90 分 · 值得反复阅读 | 艺术层

**目标:**合上书想立刻翻回第一页。

**做到:**

- 人物自带生命:成长、转变、崩溃都有过程,不突兀;前后言行统一,配角也有记忆点。
- 转折服务于人物或主题,反转不为反转,意外之中有情理。
- 伏笔埋得自然——一刷被情节带走,二刷才发现作者早有铺垫。
- 文笔流畅、干净、有画面感;情绪到位但不失控,比喻准确而不落俗套。
- 留白拿捏得稳:什么写出、什么藏起、什么交给读者补完,作者心里有数。
- 主题不被讨论,被活出——读者能从中照见自己的某段经历或困惑。
- 整体浑然:从首句到末句,语调、节奏、主题、人物紧密咬合,没有一段可以删掉。

**对本系统的意义:**Stage E 正文的最终目标。每章既要满足 60/70/80 档的可见标准,又要在比喻、留白、节奏控制上达到「想再读一遍」的水准。
````

- [ ] **Step 2: 提交**

```bash
git add backend/app/prompts/quality_rubric.md
git commit -m "feat(prompts): add four-tier quality rubric (60/70/80/90) markdown

Single source of truth for the 'final novel must reach 90+' quality
constraint. Mapped each tier onto its primary pipeline stage via
'对本系统的意义' subsection. Loaded by quality_rubric.py at import.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

## Task 3: 写加载器 + 测试(TDD)

**Files:**
- Create: `backend/app/prompts/quality_rubric.py`
- Create: `backend/tests/test_quality_rubric_prompts.py`

- [ ] **Step 1: 先写失败的测试**

写入文件 `backend/tests/test_quality_rubric_prompts.py`,内容如下(只有这一步的两条断言,后续 task 会向这个文件追加):

```python
"""Tests for quality_rubric loader and per-stage injection.

The rubric file is the single source for the 60/70/80/90 quality
criteria. This test ensures it loads correctly and that every stage's
system prompt embeds it intact.
"""
from __future__ import annotations

from app.prompts.quality_rubric import QUALITY_RUBRIC
from app.prompts.stage_focus import (
    STAGE_B_FOCUS,
    STAGE_C_FOCUS,
    STAGE_D_FOCUS,
    STAGE_E_FOCUS,
)


def test_rubric_loads_with_four_tiers():
    """quality_rubric.md is read at import; the four tier headers must be present."""
    assert "60 分" in QUALITY_RUBRIC
    assert "70 分" in QUALITY_RUBRIC
    assert "80 分" in QUALITY_RUBRIC
    assert "90 分" in QUALITY_RUBRIC


def test_each_stage_focus_is_distinct():
    """Each stage's focus line must be unique — they pin different tiers."""
    focuses = {STAGE_B_FOCUS, STAGE_C_FOCUS, STAGE_D_FOCUS, STAGE_E_FOCUS}
    assert len(focuses) == 4
```

- [ ] **Step 2: 运行测试,确认它失败**

```bash
docker compose exec api pytest tests/test_quality_rubric_prompts.py -v
```

预期输出:`ModuleNotFoundError: No module named 'app.prompts.quality_rubric'`(因为 quality_rubric.py 还没建)。

> **路径说明**:容器内工作目录是 `/app`(由 `backend/Dockerfile` 的 `WORKDIR /app + COPY . .` 决定),所以 `tests/` 在容器里是顶层目录,不带 `backend/` 前缀。本文档所有 `docker compose exec` 命令都用容器内路径;`git add` 等宿主命令仍用 `backend/...` 路径。

- [ ] **Step 3: 写加载器**

写入文件 `backend/app/prompts/quality_rubric.py`:

```python
"""Loads the four-tier quality rubric markdown at module import.

The rubric is the single source of truth for the 60/70/80/90 quality
criteria. Every stage's system prompt embeds the QUALITY_RUBRIC string
verbatim — edit quality_rubric.md to update the rubric.

Fail-fast on missing file: an empty fallback would silently bypass the
new quality constraint, masking deployment errors. Letting ImportError
crash the worker forces a visible failure that ops can fix in minutes.
"""
from __future__ import annotations

from pathlib import Path

_RUBRIC_PATH = Path(__file__).parent / "quality_rubric.md"
QUALITY_RUBRIC: str = _RUBRIC_PATH.read_text(encoding="utf-8")
```

- [ ] **Step 4: 运行测试,确认通过**

```bash
docker compose exec api pytest tests/test_quality_rubric_prompts.py -v
```

预期输出:`2 passed`。

- [ ] **Step 5: 提交**

```bash
git add backend/app/prompts/quality_rubric.py backend/tests/test_quality_rubric_prompts.py
git commit -m "feat(prompts): load quality_rubric.md at import, fail-fast on missing

QUALITY_RUBRIC constant is read once at module load time. Missing file
raises FileNotFoundError → ImportError, which crashes the worker on
boot instead of silently falling back to empty string. Empty fallback
would bypass the new quality constraint without any signal.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

## Task 4: Stage B 注入(TDD)

**Files:**
- Modify: `backend/app/worker/stages/stage_b.py:192`
- Test: `backend/tests/test_quality_rubric_prompts.py`(追加)

Stage B 当前在 `_call_llm()` 函数内部硬编码 `system_prompt = "你是专业的小说分析助手，请按照用户要求输出JSON。"`(line 192)。注入策略:把这一行重构为模块级 `_STAGE_B_SYSTEM` 常量,前置 rubric + focus。

- [ ] **Step 1: 追加失败的测试到 `test_quality_rubric_prompts.py`**

在文件末尾追加:

```python


def test_stage_b_system_contains_rubric_and_focus():
    """Stage B's module-level system prompt must contain rubric and focus."""
    from app.worker.stages import stage_b

    assert QUALITY_RUBRIC in stage_b._STAGE_B_SYSTEM
    assert STAGE_B_FOCUS in stage_b._STAGE_B_SYSTEM
    # Original instruction must be preserved
    assert "你是专业的小说分析助手" in stage_b._STAGE_B_SYSTEM
```

- [ ] **Step 2: 运行测试,确认它失败**

```bash
docker compose exec api pytest tests/test_quality_rubric_prompts.py::test_stage_b_system_contains_rubric_and_focus -v
```

预期:`AttributeError: module 'app.worker.stages.stage_b' has no attribute '_STAGE_B_SYSTEM'`。

- [ ] **Step 3: 在 `stage_b.py` 顶部 import 区追加**

在 `backend/app/worker/stages/stage_b.py` 的 `from app.worker.failure import mark_task_failed`(line 29 附近)之后追加:

```python
from app.prompts.quality_rubric import QUALITY_RUBRIC
from app.prompts.stage_focus import STAGE_B_FOCUS
```

- [ ] **Step 4: 在 `stage_b.py` 紧接 import 之后(`logger = logging.getLogger(__name__)` 之前或之后均可)定义模块级常量**

```python
_STAGE_B_SYSTEM = (
    f"{QUALITY_RUBRIC}\n\n"
    f"## 本 stage 焦点\n{STAGE_B_FOCUS}\n\n"
    "你是专业的小说分析助手，请按照用户要求输出JSON。"
)
```

- [ ] **Step 5: 把 `_call_llm()` 函数内的 `system_prompt = ...` 那一行替换为引用常量**

定位 `backend/app/worker/stages/stage_b.py:192`,把:

```python
    system_prompt = "你是专业的小说分析助手，请按照用户要求输出JSON。"
```

改为:

```python
    system_prompt = _STAGE_B_SYSTEM
```

- [ ] **Step 6: 运行新增测试**

```bash
docker compose exec api pytest tests/test_quality_rubric_prompts.py::test_stage_b_system_contains_rubric_and_focus -v
```

预期:`1 passed`。

- [ ] **Step 7: 跑现有 Stage B 测试,确认未引发回归**

```bash
docker compose exec api pytest tests/test_stage_b.py -v
```

预期:全部通过(注入只是字符串变长,不改语义)。若有 fail,**停下来诊断,不要硬改测试**。

- [ ] **Step 8: 提交**

```bash
git add backend/app/worker/stages/stage_b.py backend/tests/test_quality_rubric_prompts.py
git commit -m "feat(stage_b): inject quality rubric into system prompt

Promote the inline system_prompt to module-level _STAGE_B_SYSTEM and
prepend the 60/70/80/90 rubric + B-stage focus. Stage B's node-card
extraction is the source of the 70/80-tier raw material; framing it
with the rubric improves character action/motivation capture.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

## Task 5: Stage C 注入(TDD)

**Files:**
- Modify: `backend/app/worker/stages/stage_c.py:220` (`_GLOBAL_CONSTANTS_SYSTEM`)、`stage_c.py:236` (`_TASK_ANALYSIS_SYSTEM`)
- Test: `backend/tests/test_quality_rubric_prompts.py`(追加)

- [ ] **Step 1: 追加失败的测试**

在 `test_quality_rubric_prompts.py` 末尾追加:

```python


def test_stage_c_global_constants_system_contains_rubric_and_focus():
    from app.worker.stages import stage_c

    assert QUALITY_RUBRIC in stage_c._GLOBAL_CONSTANTS_SYSTEM
    assert STAGE_C_FOCUS in stage_c._GLOBAL_CONSTANTS_SYSTEM
    # Preserve original schema instruction
    assert "char_whitelist" in stage_c._GLOBAL_CONSTANTS_SYSTEM


def test_stage_c_task_analysis_system_contains_rubric_and_focus():
    from app.worker.stages import stage_c

    assert QUALITY_RUBRIC in stage_c._TASK_ANALYSIS_SYSTEM
    assert STAGE_C_FOCUS in stage_c._TASK_ANALYSIS_SYSTEM
    # Preserve original schema instruction
    assert "style_analysis" in stage_c._TASK_ANALYSIS_SYSTEM
```

- [ ] **Step 2: 运行测试,确认失败**

```bash
docker compose exec api pytest tests/test_quality_rubric_prompts.py::test_stage_c_global_constants_system_contains_rubric_and_focus tests/test_quality_rubric_prompts.py::test_stage_c_task_analysis_system_contains_rubric_and_focus -v
```

预期:两条均 fail(QUALITY_RUBRIC not in ...)。

- [ ] **Step 3: 在 `stage_c.py` 顶部 import 区追加**

在 `backend/app/worker/stages/stage_c.py` 现有 import 块末尾追加:

```python
from app.prompts.quality_rubric import QUALITY_RUBRIC
from app.prompts.stage_focus import STAGE_C_FOCUS
```

- [ ] **Step 4: 改写 `_GLOBAL_CONSTANTS_SYSTEM`(line 220)**

把:

```python
_GLOBAL_CONSTANTS_SYSTEM = (
    "你是专业的小说分析助手。根据提供的小说节点卡片内容，"
    ...原文...
    "只输出JSON，不要其他内容。"
)
```

改为(只在最外层字符串拼接前置 rubric + focus 部分):

```python
_GLOBAL_CONSTANTS_SYSTEM = (
    f"{QUALITY_RUBRIC}\n\n"
    f"## 本 stage 焦点\n{STAGE_C_FOCUS}\n\n"
    "你是专业的小说分析助手。根据提供的小说节点卡片内容，"
    ...原文保持不动...
    "只输出JSON，不要其他内容。"
)
```

**严格不动原文部分**,只在开头加两段。

- [ ] **Step 5: 改写 `_TASK_ANALYSIS_SYSTEM`(line 236),同样模式**

```python
_TASK_ANALYSIS_SYSTEM = (
    f"{QUALITY_RUBRIC}\n\n"
    f"## 本 stage 焦点\n{STAGE_C_FOCUS}\n\n"
    "你是专业的小说分析助手。根据提供的小说节点卡片内容，"
    ...原文保持不动...
    "只输出JSON，不要其他内容。"
)
```

- [ ] **Step 6: 运行新增测试**

```bash
docker compose exec api pytest tests/test_quality_rubric_prompts.py -v
```

预期:Task 1-5 加起来 6 条断言全过。

- [ ] **Step 7: 跑现有 Stage C 测试 / Stage D 借用 Stage C 常量的测试,确认未引发回归**

```bash
docker compose exec api pytest tests/test_stage_c.py tests/test_stage_d.py -v
```

预期:全部通过(`test_stage_d.py:131-139` 是对 `_GLOBAL_CONSTANTS_SYSTEM` 的包含式断言,前置 rubric 不影响)。

- [ ] **Step 8: 提交**

```bash
git add backend/app/worker/stages/stage_c.py backend/tests/test_quality_rubric_prompts.py
git commit -m "feat(stage_c): inject quality rubric into both system prompts

Prepend rubric + C-stage focus to _GLOBAL_CONSTANTS_SYSTEM and
_TASK_ANALYSIS_SYSTEM. Stage C's char_whitelist trait/role extraction
is the 80-tier '人物棱角/声音指纹' anchor — explicit framing tells
the model each trait must be distinctly characterized, not generic.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

## Task 6: Stage D 注入(TDD)

**Files:**
- Modify: `backend/app/worker/stages/stage_d.py` (`_BEAT_SHEET_SYSTEM`)
- Test: `backend/tests/test_quality_rubric_prompts.py`(追加)

- [ ] **Step 1: 追加失败的测试**

```python


def test_stage_d_beat_sheet_system_contains_rubric_and_focus():
    from app.worker.stages import stage_d

    assert QUALITY_RUBRIC in stage_d._BEAT_SHEET_SYSTEM
    assert STAGE_D_FOCUS in stage_d._BEAT_SHEET_SYSTEM
    # Preserve original craft instruction
    assert "衔接硬约束" in stage_d._BEAT_SHEET_SYSTEM
```

- [ ] **Step 2: 运行,确认 fail**

```bash
docker compose exec api pytest tests/test_quality_rubric_prompts.py::test_stage_d_beat_sheet_system_contains_rubric_and_focus -v
```

- [ ] **Step 3: 在 `stage_d.py` import 区追加**

```python
from app.prompts.quality_rubric import QUALITY_RUBRIC
from app.prompts.stage_focus import STAGE_D_FOCUS
```

- [ ] **Step 4: 改写 `_BEAT_SHEET_SYSTEM`**

找到 `_BEAT_SHEET_SYSTEM = (` 的位置(可以 `grep -n "_BEAT_SHEET_SYSTEM" backend/app/worker/stages/stage_d.py` 定位),在字符串最外层括号内最前面加两段:

```python
_BEAT_SHEET_SYSTEM = (
    f"{QUALITY_RUBRIC}\n\n"
    f"## 本 stage 焦点\n{STAGE_D_FOCUS}\n\n"
    # ...原文保持不动...
)
```

- [ ] **Step 5: 运行测试**

```bash
docker compose exec api pytest tests/test_quality_rubric_prompts.py::test_stage_d_beat_sheet_system_contains_rubric_and_focus -v
```

- [ ] **Step 6: 回归测试**

```bash
docker compose exec api pytest tests/test_stage_d.py -v
```

预期:全部通过(`test_stage_d.py:151-190` 是包含式断言)。

- [ ] **Step 7: 提交**

```bash
git add backend/app/worker/stages/stage_d.py backend/tests/test_quality_rubric_prompts.py
git commit -m "feat(stage_d): inject quality rubric into _BEAT_SHEET_SYSTEM

Prepend rubric + D-stage focus. Stage D produces the 60-chapter
beat sheet — the structural backbone for the 70-tier '因果链 / 伏笔 /
节奏' criteria and the 80-tier '主题埋藏'. Explicit framing reminds
the model that each beat must connect causally to its neighbors.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

## Task 7: Stage E `_CHAPTER_SYSTEM` 注入(TDD)

**Files:**
- Modify: `backend/app/worker/stages/stage_e.py:65` (`_CHAPTER_SYSTEM`)
- Test: `backend/tests/test_quality_rubric_prompts.py`(追加)

- [ ] **Step 1: 追加失败的测试**

```python


def test_stage_e_chapter_system_contains_rubric_and_focus():
    from app.worker.stages import stage_e

    assert QUALITY_RUBRIC in stage_e._CHAPTER_SYSTEM
    assert STAGE_E_FOCUS in stage_e._CHAPTER_SYSTEM
    # Preserve inline craft instructions (verified in test_stage_e.py too,
    # but kept here as a guard against accidental deletion during injection)
    assert "章尾钩子" in stage_e._CHAPTER_SYSTEM
    assert "爽点" in stage_e._CHAPTER_SYSTEM
```

- [ ] **Step 2: 运行,确认 fail**

```bash
docker compose exec api pytest tests/test_quality_rubric_prompts.py::test_stage_e_chapter_system_contains_rubric_and_focus -v
```

- [ ] **Step 3: 在 `stage_e.py` import 区追加**

```python
from app.prompts.quality_rubric import QUALITY_RUBRIC
from app.prompts.stage_focus import STAGE_E_FOCUS
```

- [ ] **Step 4: 改写 `_CHAPTER_SYSTEM`(line 65)**

```python
_CHAPTER_SYSTEM = (
    f"{QUALITY_RUBRIC}\n\n"
    f"## 本 stage 焦点\n{STAGE_E_FOCUS}\n\n"
    # ...原文保持不动...
)
```

- [ ] **Step 5: 运行测试**

```bash
docker compose exec api pytest tests/test_quality_rubric_prompts.py::test_stage_e_chapter_system_contains_rubric_and_focus -v
```

- [ ] **Step 6: 回归测试**

```bash
docker compose exec api pytest tests/test_stage_e.py -v
```

预期:全部通过(`test_stage_e.py:136-295` 是包含式断言)。**特别留意** line 575/599/600 的 `startswith("BASE")`——它们针对动态 `retry_prompt`,不针对 `_CHAPTER_SYSTEM`,不受影响。

- [ ] **Step 7: 提交**

```bash
git add backend/app/worker/stages/stage_e.py backend/tests/test_quality_rubric_prompts.py
git commit -m "feat(stage_e): inject quality rubric into _CHAPTER_SYSTEM

Prepend rubric + E-stage focus to chapter-generation system prompt.
Stage E is where readers see the result — rubric frames the existing
inline craft instructions (四要素/爽点四拍/衔接) under the 60/80/90
tier umbrella.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

## Task 8: Stage E `_POLISH_SYSTEM` 注入(TDD)

**Files:**
- Modify: `backend/app/worker/stages/stage_e.py:173` (`_POLISH_SYSTEM`)
- Test: `backend/tests/test_quality_rubric_prompts.py`(追加)

- [ ] **Step 1: 追加失败的测试**

```python


def test_stage_e_polish_system_contains_rubric_and_focus():
    from app.worker.stages import stage_e

    assert QUALITY_RUBRIC in stage_e._POLISH_SYSTEM
    assert STAGE_E_FOCUS in stage_e._POLISH_SYSTEM
    # Preserve the seven concrete replacement rules
    assert "通用过渡词" in stage_e._POLISH_SYSTEM
    assert "万能心理标签" in stage_e._POLISH_SYSTEM
    assert "替换规则" in stage_e._POLISH_SYSTEM
```

- [ ] **Step 2: 运行,确认 fail**

```bash
docker compose exec api pytest tests/test_quality_rubric_prompts.py::test_stage_e_polish_system_contains_rubric_and_focus -v
```

- [ ] **Step 3: 改写 `_POLISH_SYSTEM`(line 173)**

注意:`stage_e.py` 的 import 在 Task 7 已经加过 `QUALITY_RUBRIC` 和 `STAGE_E_FOCUS`,本任务无需重复。

```python
_POLISH_SYSTEM = (
    f"{QUALITY_RUBRIC}\n\n"
    f"## 本 stage 焦点\n{STAGE_E_FOCUS}\n\n"
    # ...原文保持不动 ("你是中文网文资深编辑..." 开始的全部内容)...
)
```

- [ ] **Step 4: 运行新增测试**

```bash
docker compose exec api pytest tests/test_quality_rubric_prompts.py::test_stage_e_polish_system_contains_rubric_and_focus -v
```

- [ ] **Step 5: 回归测试**

```bash
docker compose exec api pytest tests/test_stage_e.py -v
```

预期:全部通过(`test_stage_e.py:35-43` 是包含式断言)。

- [ ] **Step 6: 提交**

```bash
git add backend/app/worker/stages/stage_e.py backend/tests/test_quality_rubric_prompts.py
git commit -m "feat(stage_e): inject quality rubric into _POLISH_SYSTEM

Prepend rubric + E-stage focus to the AI-flavor polish system prompt.
Polish is conditional (only when ai_flavor_score >= 5); the rubric
header keeps the rewrite anchored to 80/90-tier craft so the pass
removes AI tells without flattening literary texture.

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

---

## Task 9: 全套验证 + smoke

**Files:** 无新文件,只跑测试与验收。

- [ ] **Step 1: 跑完整 backend 测试套件**

```bash
docker compose exec api pytest tests/ -v --tb=short
```

预期:**全部通过,无新 fail**。Pre-existing failure(如有)需与基线对比;`feature/Inspection` 分支基线已有部分 work-in-progress 文件改动,跑测试前先记录 `feat/novel-analyzer` 上原始状态:

```bash
git stash push -u -m "wip: quality-90 plan local changes"
git checkout feat/novel-analyzer
docker compose exec api pytest tests/ 2>&1 | tail -5
git checkout feature/Inspection
git stash pop
docker compose exec api pytest tests/ 2>&1 | tail -5
```

期望:两次 `tail -5` 的 fail 数量一致;新代码不引入新 fail。

- [ ] **Step 2: smoke — worker 是否能起来**

```bash
docker compose restart worker
docker logs --tail 50 novel-analyzer-worker-1
```

预期:启动正常,无 `ImportError`、无 `FileNotFoundError`(rubric.md 找得到)。

- [ ] **Step 3: smoke — 注入是否真的在 LLM 调用前到位**

```bash
docker compose exec api python -c "
from app.worker.stages.stage_b import _STAGE_B_SYSTEM
from app.worker.stages.stage_c import _GLOBAL_CONSTANTS_SYSTEM, _TASK_ANALYSIS_SYSTEM
from app.worker.stages.stage_d import _BEAT_SHEET_SYSTEM
from app.worker.stages.stage_e import _CHAPTER_SYSTEM, _POLISH_SYSTEM

for name, s in [
    ('_STAGE_B_SYSTEM', _STAGE_B_SYSTEM),
    ('_GLOBAL_CONSTANTS_SYSTEM', _GLOBAL_CONSTANTS_SYSTEM),
    ('_TASK_ANALYSIS_SYSTEM', _TASK_ANALYSIS_SYSTEM),
    ('_BEAT_SHEET_SYSTEM', _BEAT_SHEET_SYSTEM),
    ('_CHAPTER_SYSTEM', _CHAPTER_SYSTEM),
    ('_POLISH_SYSTEM', _POLISH_SYSTEM),
]:
    has_60 = '60 分' in s
    has_90 = '90 分' in s
    print(f'{name}: len={len(s)} 60={has_60} 90={has_90}')
"
```

预期:6 行输出,每行 `60=True 90=True`,长度均 ≥ rubric 字数 + 原文字数(粗估 ≥ 2500 字节)。

- [ ] **Step 4: 更新 CHANGELOG**

在 `CHANGELOG.md` 顶部(在最近一条之上)插入条目:

```markdown
## 2026-05-14 — 90 分质量约束 · prompt 注入

- 新增 `backend/app/prompts/` 单源包,把《小说质量四档评级》(60/70/80/90)
  注入 Stage B/C/D/E 系统提示词(B 的内联 system、C 的两个常量、
  D 的 `_BEAT_SHEET_SYSTEM`、E 的 `_CHAPTER_SYSTEM` 与 `_POLISH_SYSTEM`)。
- 每 stage 加一行焦点提示,告诉模型本 stage 优先扛哪一档。
- 与 PRD P1/P2 兼容:rubric 是前置自约束,不增加强制门槛,不递归重写。
- 预期 token 增量 +3-6%(单任务 ~64K)。
- spec: `docs/superpowers/specs/2026-05-14-novel-quality-90-design.md`
- plan: `docs/superpowers/plans/2026-05-14-novel-quality-90-prompts.md`
```

- [ ] **Step 5: 提交 CHANGELOG**

```bash
git add CHANGELOG.md
git commit -m "docs(changelog): 90-score quality rubric prompt injection

Co-Authored-By: Claude Opus 4.7 (1M context) <noreply@anthropic.com>"
```

- [ ] **Step 6: 推送(可选,人工决定何时合并)**

```bash
git log --oneline feature/Inspection ^master | head -20
```

确认本特性产出 ~9 个提交。**不自动合并 master**——按 spec §11 验收清单,需先做 1 本小说的人工抽检。

---

## 验收(对应 spec §11)

实施完成后人工执行:

- [ ] `backend/app/prompts/{__init__.py,quality_rubric.md,quality_rubric.py,stage_focus.py}` 四文件存在
- [ ] `docker compose exec api pytest tests/test_quality_rubric_prompts.py -v` 8 条测试函数全过(共 26 条 assert)
- [ ] `docker compose exec api pytest tests/test_stage_b.py tests/test_stage_c.py tests/test_stage_d.py tests/test_stage_e.py -v` 回归全过
- [ ] 选 1 本 5-30 万字源小说在 `feature/Inspection` 上跑全流水线(参考 spec §7.4 SOP),与 `feat/novel-analyzer` 基线版对比章节级输出
- [ ] 人工主观判断 AI 味比上版**明显下降**(对照 60 档"避免"清单逐项 grep),方可合并 master

---

## 风险与回滚提示(对应 spec §9)

- **若 worker 启动后立刻 crash 且日志显示 `FileNotFoundError: quality_rubric.md`**:rubric.md 未被打包进 Docker image。检查 `backend/Dockerfile` 的 `COPY` 指令是否覆盖 `app/prompts/*.md`(通常 `COPY . .` 模式没问题,但严格 `COPY *.py` 会漏)。
- **若 LLM 输出大幅变长 / 偶发截断**:`max_tokens` 在四个 stage 都已配置(2048 / 4096),rubric 占用 system 不挤压 user;若仍异常,看是不是个别 provider 把 system 与 user 合并计算 input window——这属于 spec §9.1 列出的可控风险,触发后回滚到 §10 的"完全回滚"路径。
- **完全回滚**:`git revert <merge_commit>` 或 `git reset --hard <pre-feature-commit>`。无 schema / migration / API 变更,回滚零外部影响。
