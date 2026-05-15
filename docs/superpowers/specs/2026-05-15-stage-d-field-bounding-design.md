# Stage D beat-sheet 字段长度兜底设计

**日期**:2026-05-15
**状态**:已确认设计,待实现
**分支**:`feature/Inspection`(继续在此分支)

## 1. 背景

`beat_sheets` 表四个文本列有长度上限(`backend/app/models/beat_sheet.py:23-26`):

| 列 | 类型 |
|---|---|
| `title` | `String(60)` |
| `goal` | `String(100)` |
| `input_state` | `String(150)` |
| `output_state` | `String(150)` |

Stage D 的 `parse_beat_sheet_response`(`backend/app/worker/stages/stage_d.py:42-84`)从 LLM 的 JSON 输出里抽取这四个字段,**不做任何长度兜底**,直接交给 `BeatSheet(...)` 构造并 `save_session.commit()`(`stage_d.py:352-365`)。当 LLM(尤其 DeepSeek-V4-Pro,啰嗦倾向强)对某章某字段产出超过列上限的文本时,`commit()` 抛 `asyncpg.exceptions.StringDataRightTruncationError`。

该 `BeatSheet` save 块在 per-chapter retry try/except(`stage_d.py:304-329`,只包住 LLM 调用 + parse)**之外**,异常因此逃逸出 `handle_stage_d`,被 `consumer.py:_persist_unhandled_failure` 兜住:记录 `failure_reason`、调 `mark_task_failed(task, "D", FAILED)`(`failure.py:29-57`),并因 `"D" in AUTO_RETRY_STAGES` 排一次 auto-retry。

**这个 bug 是间歇性 / 概率性的**,不是确定性的:
- 是否触发取决于"LLM 某章某字段是否恰好超限",而 LLM 温度 > 0,每次产出不同
- Stage D 幂等(`already_done_chapters` skip),auto-retry 复活后从失败章续跑,重抽一次往往就绕过了
- 实例:任务 `0d0a096e-42b2-4a8c-82cd-2127e0c5810c` 第一次在第 20 章 `goal`(115 字 > 100)崩溃,auto-retry 一次后第 20 章重抽到 ≤100 字的 `goal`,自行恢复并推进到 `PROCESSING_E`(`auto_retry_count=1`)

间歇性使它阴险:不每次失败,偶发,排查困难;DS-V4-Pro 触发概率高,每次触发都烧掉一整轮 auto-retry(重跑 + token + wall-clock)。

## 2. 目标与非目标

### 目标

1. 在 `parse_beat_sheet_response` 的 JSON 成功分支为四个字段加长度兜底,截断到对应 `BeatSheet` 列上限(title 60 / goal 100 / input_state 150 / output_state 150)。
2. 截断时 `logger.warning` 记录字段名 + 原长 + 上限,供运营观测 prompt drift。
3. 让此类 `StringDataRightTruncationError` **与 LLM 啰嗦程度无关地永不发生**,消除无谓的 auto-retry 轮。

### 非目标

- **不加 schema / migration**(不新增 `truncated` 列;与本项目历次特性的"零 schema 变更"偏好一致)。
- **不复用 `consistency_flag` 或 `is_placeholder` 标记被截断章节**(语义污染;`consistency_flag` 本意是上下文衔接断裂,`is_placeholder` 本意是生成完全失败)。
- **不动 P3 韧性机制**:`consumer.py:_persist_unhandled_failure` + `failure.py` auto-retry 已是完整安全网,修掉根因后此异常路径不再触发;额外 P3 plumbing 是无效功(YAGNI)。
- **不在 `BeatSheet(...)` 构造处再做一次兜底**(parse 是 LLM 输出归一化唯一入口,重复防御 YAGNI)。
- **不递归回 LLM 重生超长章节**(parse 处一次性截断;违反 P2 的递归修复路径不引入)。
- **不动 placeholder 分支**(`stage_d.py:78-84` 返回空串,无需兜底)。
- **不为卡死任务做运营干预**:`0d0a096e` 已自恢复(见 §5);本特性纯预防未来复发。
- **不加 `_BEAT_FIELD_LIMITS` 与 model 的自动一致性测试**(与 Stage C `_bound_string_list` 硬编码 limit 的既有模式保持一致;靠验收清单人工核对)。

## 3. 关键决策(已确认)

| 决策点 | 选项 | 已选 |
|---|---|---|
| 修复方式 | 代码截断 / 加宽列(migration)/ prompt 约束 | **代码截断** |
| 截断留痕 | 静默+日志 / 复用 consistency_flag / 新增 truncated 列+migration | **静默截断 + 警告日志** |
| 截断位置 | parse_beat_sheet_response / BeatSheet 构造处 / 两处 | **parse_beat_sheet_response 单点** |
| P3 加固 | 补 Stage D 异常出口 / 不动(consumer 已兜) | **不动**(安全网已存在) |
| P1 vs P2 | 截断是修正(违 P2)但保覆盖(合 P1) | **明示选择 P1 优先**——字段超长是 LLM 啰嗦产物,截尾语义损失小,远好于崩溃 |

## 4. 架构

### 4.1 改动面

| 文件 | 改动 |
|---|---|
| `backend/app/worker/stages/stage_d.py` | 新增 `_BEAT_FIELD_LIMITS` 常量 + `_bound_beat_field` helper;`parse_beat_sheet_response` JSON 成功分支套用 |
| `backend/tests/test_stage_d.py` | 新增 2 个测试函数(截断 + 边界) |
| `CHANGELOG.md` | 新增 2026-05-15 条目 |

无 model / migration / API / 前端变更。

### 4.2 代码

`stage_d.py`,放在 `parse_beat_sheet_response` 定义之前:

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

`parse_beat_sheet_response` 的 JSON 成功分支(原 `stage_d.py:60-68`)改为:

```python
data = json.loads(text)
return {
    "title": _bound_beat_field("title", data.get("title", "")),
    "goal": _bound_beat_field("goal", data.get("goal", "")),
    "input_state": _bound_beat_field("input_state", data.get("input_state", "")),
    "output_state": _bound_beat_field("output_state", data.get("output_state", "")),
    "is_placeholder": False,
}
```

placeholder 分支(`stage_d.py:78-84`)不变。

### 4.3 数据流

```
LLM JSON (goal 可能 115 字)
        ↓
parse_beat_sheet_response(raw)
        ↓ json.loads OK
_bound_beat_field("goal", "...115...")  len 115 > 100
        ↓ logger.warning + 返回 s[:100]
parsed = {title≤60, goal≤100, input_state≤150, output_state≤150, is_placeholder=False}
        ↓
retry loop: is_placeholder=False → 锁定 parsed → break
        ↓
BeatSheet(...) 构造  ← 字段已 ≤ String(N)
        ↓
save_session.commit()  ← 不再 StringDataRightTruncationError
        ↓
Stage D 推进到第 60 章 → PROCESSING_E
```

异常路径不再触发;consumer 安全网 + auto-retry 保留(防其他未知异常)。

### 4.4 不变性

- **不丢章**:只截字段尾部,beat 仍写入,章数不变
- **不阻断**:静默截断,任务正常走终态
- **不递归**:parse 一次性截断,不回 LLM
- **常量一致性**:`_BEAT_FIELD_LIMITS` 的值必须等于 `BeatSheet` model `String(N)`,靠验收清单人工核对

## 5. 卡死任务 `0d0a096e` 处理

**无需任何操作。** 该任务已通过 auto-retry + LLM 非确定性自行恢复(`status=PROCESSING_E`,`auto_retry_count=1`,`next_auto_retry_at=NULL`)。本特性纯预防未来复发,不针对此任务做运营干预。

## 6. 错误处理

| 场景 | 处理 |
|---|---|
| 字段恰好等于上限(len == limit) | `len(s) > limit` 为 False → 不截,原样返回(闭区间) |
| 字段为 `None` / 缺失 | `value or ""` → `""`,`len 0 > limit` False → 返回 `""`(与原 `data.get(..., "")` 行为一致) |
| JSON decode 失败(placeholder 分支) | 不经过 `_bound_beat_field`,返回空串,行为不变 |
| 截断后语义被砍半句 | 接受(§3 已明示 P1 优先);warning 日志留痕供人工观测 |
| 其他未知 DB 异常(非长度) | 仍逃逸到 consumer `_persist_unhandled_failure` → FAILED + auto-retry(既有安全网,本特性不改) |

不预防(YAGNI):字段含 surrogate / 非法 unicode(`String` 列接受任意 unicode,截断按 Python `len()` 字符数,与 PG `character varying(N)` 的字符计数一致);`_BEAT_FIELD_LIMITS` 漏 key(`name` 是本文件内 4 个字面量调用,不存在动态 key)。

## 7. 测试策略

### 7.1 `tests/test_stage_d.py` 新增 2 个测试函数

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

### 7.2 回归

`test_stage_d.py` 现有 `parse_beat_sheet_response` 测试(JSON 成功、placeholder、markdown fence 剥离)字段都短,bounding 不改其结果,必须继续通过。改前后跑 `pytest tests/test_stage_d.py` 对比无新增 fail。

### 7.3 不做的测试

| 不做 | 理由 |
|---|---|
| 真 DB 验证 INSERT 不溢出 | bounding 后字段数学上必 ≤ 上限,DB 约束不可能违反 |
| 真 LLM 产出超长 | 昂贵不稳定;`json.dumps` 构造等价 |
| `_bound_beat_field` 单测 | 私有实现细节;经 `parse_beat_sheet_response` 黑盒覆盖 |
| `_BEAT_FIELD_LIMITS` 与 model 自动一致性测试 | 与 Stage C `_bound_string_list` 硬编码模式一致;验收清单人工核对 |

## 8. 与 PRD 原则的关系

| 原则 | 关系 |
|---|---|
| **P1** 覆盖完整 > 质量完美 | **强化**。截断保任务推进,不因单字段超长崩溃 |
| **P2** 标记而非修正 | **明示让步**。截断是修正;§3 已记录这是 deliberate trade-off,P1 在此优先 |
| **P3** Worker 不等待用户 | **不影响**。consumer 安全网 + auto-retry 既有;修复后此路径不触发 |
| **P4** 生成与清洗解耦 | **强化**。parse 处归一化是后端规则,不依赖 LLM 格式 |
| **P5** 网络重试 ≠ 业务重试 | **不影响** |
| **P6** 能规则就不用模型 | **强化**。截断是纯规则,零 LLM |

## 9. 风险与回滚

| 风险 | 影响 | 缓解 |
|---|---|---|
| 截断让 beat 语义不完整,影响 Stage E 章节质量 | 个别章节大纲尾部信息丢失 | warning 日志可观测;若高频触发说明 Stage D system prompt 的"20-40字/30-50字"约束对 DS-V4-Pro 无效,后续可在 prompt 加强或改模型方案(本特性范围外) |
| `_BEAT_FIELD_LIMITS` 与 model 失同步(未来有人改 model String(N) 没改这里) | 截断到错误长度,可能仍溢出或过度截断 | 验收清单人工核对;Stage C 同模式已运行,风险等级一致可接受 |

**回滚**:`git revert <commit>`。单文件逻辑改动 + 测试 + CHANGELOG,无 schema,回滚零外部影响。

## 10. 后续工作(本 spec 不涉及)

- 若 warning 日志显示 DS-V4-Pro 高频触发截断,考虑在 Stage D `_BEAT_SHEET_SYSTEM` 强化字数约束引导,或评估模型方案(单独 spec)
- 若未来需要"被截断章节"在 UI 可见,再评估是否值得加 schema(届时单独 spec)

## 11. 验收

- [ ] `_BEAT_FIELD_LIMITS` 四值 == `BeatSheet` model `String(N)`:title 60 / goal 100 / input_state 150 / output_state 150(人工对照 `backend/app/models/beat_sheet.py:23-26`)
- [ ] `_bound_beat_field` 与改后的 `parse_beat_sheet_response` 已就位
- [ ] 2 个新测试通过
- [ ] `pytest tests/test_stage_d.py` 全绿,无回归
- [ ] 完整 `pytest tests/` 无新增 fail(基线 225 passed）
- [ ] 部署后人工抽检:新任务(或现有任务自然续跑)Stage D 推进过原本会超限的章节,任务到达 `DONE`/`DONE_DEGRADED`,且 worker 日志能看到 `over limit ... truncating` 警告(若该 LLM 产出确实超限)
