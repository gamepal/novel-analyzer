# 生成小说质量约束 · 四档评级 prompt 注入设计

**日期**:2026-05-14
**状态**:已确认设计,待实现
**分支**:`feature/Inspection`

## 1. 背景

当前小说生成流水线(Stage B/C/D/E/F)已有以下质量控制:

- **Stage E 内联匠艺指令**:每章四要素、爽点四拍、衔接规则、人称约束
- **`backend/app/services/validator.py` 检测器**:`detect_ai_flavor`(AI 高频句式)、`check_chapter_craft`(weak_hook / missing_feedback)、字数窗 900-2000、`new_character`、`circuit_breaker` ≥31 → `QUALITY_ERROR`
- **终态**:`DONE` / `DONE_DEGRADED`(瑕疵但可下载)/ `FAILED` / `OVERLIMIT` / `QUALITY_ERROR`

用户提出新约束:**最终小说质量需达到 90 分以上**,并给出"60 分(去 AI 味)/ 70 分(故事立得起)/ 80 分(人物有血肉)/ 90 分(值得反复阅读)"四档评级标准,逐级累加。

## 2. 目标与非目标

### 目标

1. 把四档质量标准编译进 Stage B/C/D/E 的 system prompt,作为**生成时自约束**。
2. 维持单一源(`backend/app/prompts/quality_rubric.md`),四个 stage 加载同一份文件,改动只需改一处。
3. 每个 stage 附加一行"焦点提示",告诉模型本 stage 优先扛哪一档(B:70/80 源头;C:80;D:70/80;E:60/80/90)。
4. 与现有 PRD 原则 P1(覆盖完整 > 质量完美)、P2(标记而非修正)兼容:rubric 是**前置自约束**,validator 检测器是**事后审计**;`DONE_DEGRADED` 仍可下载,不引入新的强制门槛。

### 非目标

- **不引入 LLM-as-judge 评分 stage**(用户明确否决)。
- **不引入"<90 分自动重写"循环**(违反 P2,token 成本不可控)。
- **不引入新的终态**(`QUALITY_ERROR` 触发条件不变,仍是 flagged ≥31)。
- **不删除 / 重写 validator.py 现有检测器**(它们与 rubric 同向、互补)。
- **不修改 Stage E 内联匠艺指令**(每章四要素、爽点四拍等比 rubric 更具体可执行,保留)。
- **不修改 Stage F 组装与终态判定**。
- **不修改前端**(本特性纯后端)。
- **不保证"90 分必达"**——rubric 是 aspirational,实际质量靠模型能力 + 人工抽检验证。

## 3. 关键决策路径(已确认)

| 决策点 | 选项 | 已选 |
|---|---|---|
| 90 分约束的强制方式 | 评分+重写 / 评分+硬门槛 / 评分+标记 / **纯 prompt** | **纯 prompt,不做事后评分** |
| 作用范围 | 仅 E / C+D+E / **B+C+D+E** | **B+C+D+E(起点就打高)** |
| 标准载体形态 | **单源全文注入** / 单源切片注入 / 压缩清单 | **单源 + 各 stage 全文注入** |

## 4. 架构

### 4.1 新增目录与文件

```
backend/app/prompts/                    (新建包)
├── __init__.py                          空
├── quality_rubric.md                    用户给的四档原文,加 front matter 与"对本系统的意义"小段
├── quality_rubric.py                    模块加载期读取 .md → QUALITY_RUBRIC 常量
└── stage_focus.py                       STAGE_B_FOCUS / STAGE_C_FOCUS / STAGE_D_FOCUS / STAGE_E_FOCUS
```

### 4.2 注入点

| Stage | 文件 | 注入位置 | 说明 |
|---|---|---|---|
| B | `backend/app/worker/stages/stage_b.py` | 新增 `_STAGE_B_SYSTEM` 常量,在 `call_with_fallback(...)` 调用处加 `system=` 参数 | Stage B 现状无 system prompt,本次补上 |
| C | `backend/app/worker/stages/stage_c.py:220` `_GLOBAL_CONSTANTS_SYSTEM` | 前置 `f"{QUALITY_RUBRIC}\n\n## 本 stage 焦点\n{STAGE_C_FOCUS}\n\n"` | 原有内容不动 |
| C | `backend/app/worker/stages/stage_c.py:236` `_TASK_ANALYSIS_SYSTEM` | 同上 | 同上 |
| D | `backend/app/worker/stages/stage_d.py` `_BEAT_SHEET_SYSTEM` | 同上 | 同上 |
| E | `backend/app/worker/stages/stage_e.py:65` `_CHAPTER_SYSTEM` | 同上 | 章节生成系统提示,每章必走;现有"每章四要素""爽点四拍""衔接要求"等内联匠艺指令**保留在原位** |
| E | `backend/app/worker/stages/stage_e.py:173` `_POLISH_SYSTEM` | 同上 | 去 AI 味改写系统提示,仅 `ai_flavor_score ≥ 5` 时触发;现有 7 条具体替换规则**保留在原位**——它们已是 60 档"去 AI 味"的可执行细化,rubric 仅作为 90 档总目标的心智框架,防止过度改写丢失 80/90 档质感 |

### 4.3 数据流

```
quality_rubric.md  ──┐
                     │  (worker / api 启动时一次 Path.read_text)
stage_focus.py    ──┤
                     ▼
              QUALITY_RUBRIC + STAGE_X_FOCUS
                     │
        ┌────────────┼────────────┐
        ▼            ▼            ▼
   Stage B sys   Stage C sys   Stage D sys   Stage E sys
  (新增)        (前置)        (前置)        (前置)
        │            │            │            │
        └──── call_with_fallback(system=...) ──┘
                     │
                     ▼
                LLM (Anthropic / Moonshot / DeepSeek / Gemini)
```

## 5. 实现细节

### 5.1 `quality_rubric.md` 内容编排

直接采用用户提供的四档原文,做三点轻规整(不改语义):

- **YAML front matter**:`title` / `version` / `effective`
- **四档之间用 `---` 分隔**
- **每档结尾加"对本系统的意义"一小段**——把抽象档位拍到流水线职责

骨架(60 档示例,其余三档结构相同):

```markdown
---
title: 小说质量四档评级
version: 1
effective: 2026-05-14
---

# 总目标
最终小说质量必须达到 90 分以上。下列四档逐级累加,下一级默认包含上一级要求。

---

## 60 分 · 去 AI 味 | 文字层
**目标**:让人看不出是 AI 写的。
**做到**:
- 对话像真人——有停顿、有情绪、有潜台词,不是两个人互相解释设定。
- 描写追求准确而非华丽……
- 叙事腔调全文统一……

**避免**:
- 说明文衔接词:"首先""其次""总而言之""综上所述"。
- AI 高频句式:"不仅……而且""仿佛……一般"……
- 形容词三连堆叠……
- 用"她明白了""他意识到"直接告诉读者人物心理……

**对本系统的意义**:这是 Stage E 正文的最低及格线。每章生成时主动避开
上述句式与堆叠,叙事腔调全本统一。
```

完整 .md 见实施计划中的"内容清单"附件。

### 5.2 `stage_focus.py` 四档焦点

| 常量 | 内容 |
|---|---|
| `STAGE_B_FOCUS` | 你提取的节点卡是 70/80 档的源头——把人物行为、动机、关键转折准确捕捉,后续 stage 才有"立得起来"的素材。 |
| `STAGE_C_FOCUS` | 你产出的人物档案与世界观决定 80 档(人物棱角、声音指纹、世界观自洽)。`trait` 字段必须给每人一个独有的"让人略感不适或意外的一面",不可雷同。 |
| `STAGE_D_FOCUS` | 你产出的 60 章节拍决定 70 档(因果链、伏笔、节奏)与 80 档(主题埋藏)。每章 beat 之间必须能用"因为前一章 X,所以本章 Y"串起;伏笔必须在 ±3 章内有回收节点。 |
| `STAGE_E_FOCUS` | 你产出的正文必须同时扛 60(去 AI 味)、80(细节服务功能)、90(留白/比喻/腔调)。Stage E 是用户能直接读到的层——前面 stage 的所有铺垫,最终都要在你笔下兑现。 |

### 5.3 加载方式

```python
# backend/app/prompts/quality_rubric.py
from pathlib import Path

_RUBRIC_PATH = Path(__file__).parent / "quality_rubric.md"
QUALITY_RUBRIC: str = _RUBRIC_PATH.read_text(encoding="utf-8")
```

模块加载期一次读盘,运行期零开销。`pytest` 直接读真实文件,无需 mock。

### 5.4 注入模板

```python
# 通用注入辅助(可以直接在各 stage 文件内联,不必抽公共函数,YAGNI)
_PREFIX = f"{QUALITY_RUBRIC}\n\n## 本 stage 焦点\n{STAGE_X_FOCUS}\n\n"
_STAGE_X_SYSTEM = _PREFIX + "[原有 system 内容]"
```

### 5.5 Token 验算

- rubric 全文 ~700 token,focus 行 ~50 token,合计每次注入 ~750 token
- 单任务总开销(最低):B (1×) + C (2×) + D (1×) + E `_CHAPTER_SYSTEM` (60×) = 64 × 750 ≈ **48K token / 任务**
- 加上 polish:若 60 章全部触发 polish(`ai_flavor_score ≥ 5`),额外 60 × 750 = 45K;实际触发率历史约 30-40%,期望额外 ~16K
- 总增量预期 **48K + ~16K ≈ 64K / 任务**;当前一本书 token 总量约 1-2M,增量约 **+3-6%**,可接受

## 6. 错误处理

| 场景 | 处理 | 理由 |
|---|---|---|
| `quality_rubric.md` 缺失 / 不可读 | 加载期 `Path.read_text()` 抛 `FileNotFoundError` → ImportError → 进程起不来 | 静默回退到空字符串等于绕过新约束,运维无感。让进程崩溃 → docker restart loop → 5 分钟修复 |
| LLM provider system 字段过大 | **不预防**,真出问题再加 fallback | rubric ~750 token,所有 provider 上限都远超 |
| rubric.md 语法被改坏 | **不处理** | markdown 是给 LLM 看的,不依赖严格解析 |
| 不同 LLM 对 rubric 理解程度不同 | **不处理** | 归模型选择问题,不归本特性 |
| rubric 与下游匠艺指令冲突 | **不预防**,prompt 优先级:具体 > 抽象 | rubric 是抽象层,内联指令是具体层,二者同向 |
| 注入失败的运行时回退 | **不存在** | 加载期 fail-fast 已覆盖,运行期没有"局部注入失败"模式 |

## 7. 测试策略

### 7.1 单元测试:`backend/tests/test_quality_rubric_prompts.py`(新增)

```python
def test_rubric_file_loads_with_four_tiers():
    assert "60 分" in QUALITY_RUBRIC
    assert "70 分" in QUALITY_RUBRIC
    assert "80 分" in QUALITY_RUBRIC
    assert "90 分" in QUALITY_RUBRIC

def test_each_stage_focus_distinct():
    assert len({STAGE_B_FOCUS, STAGE_C_FOCUS, STAGE_D_FOCUS, STAGE_E_FOCUS}) == 4

def test_stage_b_system_contains_rubric_and_focus():
    assert QUALITY_RUBRIC in stage_b._STAGE_B_SYSTEM
    assert STAGE_B_FOCUS in stage_b._STAGE_B_SYSTEM

def test_stage_c_global_constants_system_contains_rubric():
    assert QUALITY_RUBRIC in stage_c._GLOBAL_CONSTANTS_SYSTEM

def test_stage_c_task_analysis_system_contains_rubric():
    assert QUALITY_RUBRIC in stage_c._TASK_ANALYSIS_SYSTEM

def test_stage_d_beat_sheet_system_contains_rubric():
    assert QUALITY_RUBRIC in stage_d._BEAT_SHEET_SYSTEM

def test_stage_e_chapter_system_contains_rubric():
    assert QUALITY_RUBRIC in stage_e._CHAPTER_SYSTEM

def test_stage_e_polish_system_contains_rubric():
    assert QUALITY_RUBRIC in stage_e._POLISH_SYSTEM

def test_stage_e_existing_craft_instructions_preserved():
    """rubric 注入后,'四要素'/'四拍' 等内联匠艺指令不丢"""
    assert "四要素" in stage_e._CHAPTER_SYSTEM or "钩子" in stage_e._CHAPTER_SYSTEM
    assert "四拍" in stage_e._CHAPTER_SYSTEM or "爽点" in stage_e._CHAPTER_SYSTEM

def test_stage_e_polish_replacement_rules_preserved():
    """rubric 注入后,_POLISH_SYSTEM 的 7 条替换规则不丢"""
    assert "通用过渡词" in stage_e._POLISH_SYSTEM
    assert "万能心理标签" in stage_e._POLISH_SYSTEM
    assert "替换规则" in stage_e._POLISH_SYSTEM
```

### 7.2 回归测试

已有 `test_stage_b.py` / `test_stage_d.py` / `test_stage_e.py` 中若有"prompt 以 X 开头"类强假设,需改成"prompt **包含** X"。这是必要的小范围修订,不算改测试意图。

### 7.3 不做的测试

| 不做 | 理由 |
|---|---|
| LLM-as-judge 评分测试 | 评分方案被否决 |
| E2E 跑完 60 章对比质量 | LLM 调用昂贵不稳定,不归 CI |
| rubric 文本快照 | rubric 会迭代,快照只增 churn |
| Mock LLM 验证注入被消费 | 直接断言 system 字符串即可 |

### 7.4 人工抽检 SOP(合并后执行,本 spec 不涉及代码)

1. 选 3 本已跑过的源小说,在 `feature/Inspection` 上重跑全流水线。
2. 与旧版输出做章节级 diff,重点比对:60 章里包含"与此同时""他知道""新的征程"等典型 AI 味词的章节数,期望显著下降。
3. 抽 5 章交人工对照四档清单逐项打钩。目标:60 档全过、70/80 档 ≥80% 项目过、90 档主观"读得下去且想翻第二页"。
4. 达标 → 更新 `CHANGELOG.md`;未达标 → `FEEDBACK.md` 记录差距,作为下一轮迭代输入。

## 8. 与现有 PRD 原则的关系

| 原则 | 与本特性的关系 |
|---|---|
| **P1** 覆盖完整 > 质量完美 | **兼容**。rubric 不引入新的强制门槛,`DONE_DEGRADED` 仍可下载 |
| **P2** 标记而非修正 | **兼容**。rubric 是前置约束,不引入递归重写 |
| **P3** Worker 不等待用户 | **无影响**。注入只是字符串拼接,不引入新等待点 |
| **P4** 生成与清洗解耦 | **无影响**。F 阶段解析逻辑不变 |
| **P5** 网络重试 ≠ 业务重试 | **无影响**。HTTP 重试在 `retry_with_backoff` 层,与 prompt 内容无关 |
| **P6** 能规则就不用模型 | **兼容**。本特性只增强已有的模型调用,不取代任何规则检查 |

**PRD 是否需要更新**:可选。若希望明示,在 `PRD.md` § 4(核心业务规则)末尾加一条"4.x 质量自约束:Stage B/C/D/E 系统提示词内置《小说质量四档评级》,作为生成时自约束,不引入强制门槛"。这一步**不在本 spec 的硬性交付范围内**,由实施计划决定是否捎带。

## 9. 风险与回滚

### 9.1 风险

| 风险 | 影响 | 缓解 |
|---|---|---|
| LLM 加长 system prompt 后 user prompt 被挤压(尤其 E 阶段 chunk_size 紧的小说) | 章节生成质量反降 | rubric ~750 token 在所有当前 provider 上限内安全;若实测确有边界本,后续按需把 rubric 切片(降级到 §3 决策表第二项) |
| rubric 与现有内联匠艺指令"打架"(如 rubric 说"留白",内联说"爽点四拍必须 250-300 字反馈") | 模型选择困难,输出风格不稳 | 内联匠艺指令具体度更高、置于 prompt 后段,模型实证倾向于"具体指令优先";若实测有冲突,在内联指令前加一句"以下要求在 rubric 90 档原则下执行" |
| 模型对 700+ token 哲学性文本"敷衍执行"(rubric 写得再好,模型还是产出 AI 味) | 90 分目标落空 | 人工抽检兜底;若实测无效,转向方案 1(评分+重写),但那是另一个 spec |

### 9.2 回滚

**完全回滚:** `git revert <merge_commit>` —— 本特性新增的 4 个文件 + 4 处 prompt 注入点是局部改动,无 DB schema / migration / API 契约变化,回滚零风险。

**部分回滚(关闭某 stage 的注入):** 临时把 `_STAGE_X_SYSTEM` 前置部分注释即可,无需改 quality_rubric.md / stage_focus.py。

## 10. 后续工作(本 spec 不涉及)

- v2:若人工抽检显示纯 prompt 不足以稳定上 90,可考虑增加 **LLM-as-judge 评分 stage**(Stage F 之后,生成总分 + 单章分,写入 `task_analyses` 新字段)。这是另一个 spec。
- v3:若评分稳定,可引入**章节级重写**(违反 P2,需 PRD 修订)。这是更远的 spec。

## 11. 验收

- [ ] `backend/app/prompts/{__init__,quality_rubric.md,quality_rubric.py,stage_focus.py}` 四文件存在
- [ ] `test_quality_rubric_prompts.py` 全部测试通过
- [ ] `test_stage_b.py` / `test_stage_d.py` / `test_stage_e.py` 回归通过
- [ ] 人工抽检 1 本小说,主观判断"AI 味比上版明显下降",方进入 master 合并
