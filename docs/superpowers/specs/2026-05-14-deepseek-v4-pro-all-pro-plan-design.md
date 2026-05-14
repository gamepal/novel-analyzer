# DeepSeek V4-Pro 全 Pro 限时方案设计

**日期**:2026-05-14
**作者**:zhaoming（与 Claude 协作）
**状态**:已确认设计,待实现

## 1. 背景

DeepSeek V4-Pro 当前处于 **75% 折扣促销期**(input cache miss $0.435/M、output $0.87/M),折扣后价格仅约为 v4-flash 的 3 倍,远低于其他厂商的旗舰模型。趁此窗口期,我们希望补充一个 **全 Pro 主力 + 跨厂商兜底** 的高质量模型方案,作为「DS V4 高质 · Pro 主力」之外的可选项。

差异化定位:
- 现有 `DeepSeek V4 高质 · Pro 主力`:`B=flash, CD/E=Pro`,fallback 全部走同厂 `flash`。当 DeepSeek 整体抖动 / 限流时,fallback 也跟着挂。
- 本方案:**B/CD/E 全部 Pro 主力**,**fallback 全部切到 Moonshot Kimi-K2.6**。Pro 拉满质量,Kimi 提供真正的跨厂商高可用。

折扣窗口结束时本方案需要回滚(deactivate),不影响其它方案。

## 2. 目标与非目标

### 目标

1. 在 `model_plans` 表新增一行 `Pro 旗舰 · 限时全 Pro / Kimi-K2.6 兜底`,active=true。
2. 让代码栈识别 `kimi-*` 前缀的模型 ID,复用现有 Moonshot adapter / API key / base URL。
3. 提供一键回滚路径:折扣结束时通过 `UPDATE ... SET is_active=false` 即可下架,不需改代码。

### 非目标

- 不修改任何现有 ModelPlan 行(全部保留,作为回滚兜底)。
- 不引入新的 LLM Provider adapter(Kimi 与 Moonshot 共用 OpenAI 兼容接口)。
- 不调整 Stage B/C/D/E 的并发参数 / prompt / 重试策略。
- 不做跨厂商 prompt 风格归一(fallback 到 Kimi 时风格突变是已知 trade-off,本次不处理)。
- 不实现自动到期下架定时任务(手动 SQL 回滚已足够,且更安全)。

## 3. 关键设计

### 3.1 ModelPlan 行(数据)

| 字段 | 值 |
|---|---|
| `plan_name` | `Pro 旗舰 · 限时全 Pro / Kimi-K2.6 兜底` |
| `stage_b_primary` | `deepseek-v4-pro` |
| `stage_b_fallback` | `kimi-k2.6` |
| `stage_cd_primary` | `deepseek-v4-pro` |
| `stage_cd_fallback` | `kimi-k2.6` |
| `stage_e_primary` | `deepseek-v4-pro` |
| `stage_e_fallback` | `kimi-k2.6` |
| `is_active` | `true` |

通过新建脚本 `backend/scripts/create_all_pro_plan.py` 写入,**幂等**(若已存在同 `plan_name` 的行,跳过 INSERT,只在缺失时创建)。

### 3.2 Provider 前缀识别(代码改动)

`kimi-k2.6` 不以 `moonshot` 开头,当前 `_provider_for_model` 与 `_PROVIDER_MAP` 都会抛 `ValueError: Unknown model: kimi-k2.6`,任务一开跑即崩。两处必改:

**`backend/app/llm/adapter.py`**:
```python
_PROVIDER_MAP = {
    "claude":   "anthropic",
    "moonshot": "moonshot",
    "kimi":     "moonshot",   # 新增:Kimi K2 系列复用 Moonshot 通道
    "gemini":   "gemini",
    "deepseek": "deepseek",
}
```

**`backend/app/worker/stages/stage_b.py`** 中的 `_provider_for_model`:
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

API key 走 `settings.moonshot_api_key`,base URL 走 `settings.moonshot_base_url`(`https://api.moonshot.cn/v1`),与 Kimi 官方文档一致,**无需新 adapter 类**。

### 3.3 测试

- **`backend/tests/test_llm_adapter.py`**:增加用例,验证 `_detect_provider("kimi-k2.6") == "moonshot"`,且 `create_adapter("kimi-k2.6", "fake-key")` 返回 `MoonshotAdapter` 实例(不打真接口)。
- **`backend/tests/test_llm_providers.py`**:增加用例,验证 `_provider_for_model("kimi-k2.6") == "moonshot"`,且 `_env_api_key("moonshot")` 命中 `moonshot_api_key`。
- **手工冒烟**:
  1. 短篇测试小说(~5k 字)选「Pro 旗舰」方案,跑完一遍,期望 `token_logs` 中所有 `is_fallback=false` 且 `model_name='deepseek-v4-pro'`。
  2. 临时把 `api_credentials` 表中 deepseek 的 key 改无效,再跑一遍,期望 fallback 自动切到 `kimi-k2.6` 并跑完(可能需要一次 manual restart 触发 retry)。

### 3.4 回滚

折扣结束当天:
```sql
UPDATE model_plans
   SET is_active = false
 WHERE plan_name = 'Pro 旗舰 · 限时全 Pro / Kimi-K2.6 兜底';
```
- 前端方案选择列表中此条目消失,新任务无法选择。
- 老任务的 `model_plan_id` 仍指向此行,run_no retry 行为不受影响(读 `model_plans` 不依赖 `is_active`)。
- 代码侧 `kimi` 前缀识别保留,后续若再用 Kimi 模型也无需重新改。

## 4. 成本预期

单本 60 章中篇任务(全主力命中,无 fallback)的粗略 token 量级:

| 阶段 | 输入 token | 输出 token | 本方案花费(¥) |
|---|---|---|---|
| B(20 切片 × ~4k 输入 + ~1k 输出) | 100k | 20k | 0.32 + 0.13 = 0.45 |
| CD(C 双调用 + D 60 章节大纲) | 600k | 120k | 1.89 + 0.76 = 2.65 |
| E(60 章 × 3k 输入 × ~1.5 平均 polish) | 360k | 240k | 1.13 + 1.51 = 2.64 |
| **合计** | **1.06M** | **0.38M** | **~¥5.7 / 任务** |

汇率取 ¥7/$,Pro 折扣后 input ¥3.15/M、output ¥6.30/M。

对比基准:
- 现有 `DS V4 高质 · Pro 主力`(B 走 flash):约 ¥5.3 / 任务,本方案 +¥0.4(B 段升 Pro 的代价)。
- 折扣结束后(Pro 价格回升 4×):同样 token 量将达 ~¥22 / 任务 — **必须回滚**。

Fallback 触发时 Kimi K2.6 单价 ¥6.5 输入 / ¥27 输出,显著高于 Pro;但 fallback 命中率应 < 5%,影响可忽略。

## 5. 风险

- **冗长输出**:Pro 在 Stage D 容易超 title/goal/state 长度上限。已有 `stage_d.py:362` 的截断防御覆盖,本方案无新增风险。
- **fallback 风格突变**:DS-Pro 与 Kimi K2.6 的中文叙述风格差异较大,fallback 触发时本章风格会跳变。属已知 trade-off,本次不处理。
- **kimi-k2.6 ID 漂移**:Kimi 偶有改名习惯(K2.5 / K2-thinking 多个变体并存)。若官方下线 `kimi-k2.6`,fallback 调用会 404。监控建议:在 `model_health` 中加 Kimi 的 health check(后续工单)。
- **忘记回滚**:折扣到期后若未 deactivate,单任务成本骤增 4×。需要在 plan 描述或运维 wiki 中明确截止日期(具体日期由用户填入,本设计不写死)。

## 6. 实施步骤(给后续 plan / impl 用)

按依赖顺序:

1. 改 `backend/app/llm/adapter.py`:`_PROVIDER_MAP` 增 `"kimi": "moonshot"`。
2. 改 `backend/app/worker/stages/stage_b.py`:`_provider_for_model` 增 `kimi` 分支。
3. 加测试:`test_llm_adapter.py` + `test_llm_providers.py` 各加 1 个 case。
4. 新建 `backend/scripts/create_all_pro_plan.py`:幂等插入 ModelPlan 行。
5. 在 dev 环境执行脚本,前端确认方案下拉中出现新条目。
6. 跑短篇冒烟(主力 + 强制 fallback 各一次)。
7. 写一句话进 `CHANGELOG.md`,提示「Pro 旗舰方案上线 / 折扣结束后通过 SQL 回滚」。
