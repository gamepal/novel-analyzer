# DeepSeek V4-Pro 策划 + Kimi K2.6 扩写 限时方案设计

**日期**:2026-05-14
**状态**:已确认设计,待实现(2026-05-14 第 1 次修订:Stage E 改 Kimi)

## 1. 背景

DeepSeek V4-Pro 当前处于 **75% 折扣促销期**(input cache miss $0.435/M、output $0.87/M),折扣后价格约为 v4-flash 的 3 倍,显著低于其他厂商旗舰。趁此窗口期补充一个 **「DS-Pro 策划 + Kimi-K2.6 扩写」的限时方案**,与现有 11 个方案差异化共存。

**初版设计中曾打算 B/CD/E 全部走 DS-Pro**,但跑实测后发现 `token_logs` 显示 DS-Pro 在 Stage E 长度硬约束(900–2000 字)上的 **regen 率达 131%**(deepseek-v4-flash 为 137%),与 `seed_model_plans_deepseek_moonshot.sql` 注释里记录的运维结论一致 —— Stage E 用 DS 系列实际会因为反复重写浪费 50% + 输出 token。**故 Stage E 主力改为 kimi-k2.6**(256K 上下文、新一代 Moonshot 旗舰),fallback 统一为已验证稳定的 `moonshot-v1-128k`。

差异化定位:
- 现有 `DeepSeek V4 高质 · Pro 主力`(active=t):`B=flash, CD/E=Pro`,fallback 全部走同厂 `flash`。其 Stage E 选型与上述实测结论相悖,长期看会被淘汰。
- 现有 `混合最优 · DS 策划 + Moonshot 扩写`(active=t):`B=flash, CD=Pro, E=moonshot-v1-128k`。理念与本方案最接近,但 Stage B 用 flash,且 Stage E 用旧版 Moonshot SKU。
- 本方案:`B=DS-Pro, CD=DS-Pro, E=kimi-k2.6`,**fallback 全部 `moonshot-v1-128k`**。
  - 相对 `混合最优`:Stage B 升 Pro(吃满折扣)、Stage E 升 Kimi(更新一代,256K 上下文)。
  - 相对 `DS V4 高质 · Pro 主力`:Stage E 换掉 regen 灾区,且 fallback 跨厂商真 HA。

折扣窗口结束时本方案需要 deactivate,不影响其它方案。

## 2. 目标与非目标

### 目标

1. `model_plans` 表新增一行 `Pro 策划 · 限时 DS-Pro / Kimi-K2.6 扩写`,active=true。
2. 让代码栈识别 `kimi-*` 前缀的模型 ID,复用现有 Moonshot adapter / API key / base URL。
3. 提供一键回滚路径:折扣结束时 `UPDATE ... SET is_active=false` 即可下架,无需改代码。

### 非目标

- 不修改任何现有 ModelPlan 行(全部保留,既作回滚兜底,也保留作为对照实验)。
- 不引入新 LLM Provider adapter(Kimi 与 Moonshot 共用 OpenAI 兼容接口、同 API key、同 base URL)。
- 不调整 Stage B/C/D/E 的并发参数 / prompt / 重试策略。
- 不做跨厂商 prompt 风格归一(fallback 触发时风格突变是已知 trade-off)。
- 不自动到期下架(手动 SQL 回滚已足够,且更安全)。

## 3. 关键设计

### 3.1 ModelPlan 行

| 字段 | 值 |
|---|---|
| `plan_name` | `Pro 策划 · 限时 DS-Pro / Kimi-K2.6 扩写` |
| `stage_b_primary` | `deepseek-v4-pro` |
| `stage_b_fallback` | `moonshot-v1-128k` |
| `stage_cd_primary` | `deepseek-v4-pro` |
| `stage_cd_fallback` | `moonshot-v1-128k` |
| `stage_e_primary` | `kimi-k2.6` |
| `stage_e_fallback` | `moonshot-v1-128k` |
| `is_active` | `true` |

通过 SQL 种子文件 `backend/scripts/seed_model_plans_pro_kimi.sql` 写入,**幂等**(`WHERE NOT EXISTS` 跳过同 `plan_name` 已存在的行)。延续 `seed_model_plans_deepseek_moonshot.sql` 的模式而不是新写 Python 脚本,这样可以直接走 `psql` 不依赖 api 镜像内已安装的依赖。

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

API key 走 `settings.moonshot_api_key`,base URL 走 `settings.moonshot_base_url`(`https://api.moonshot.cn/v1`),与 Kimi 官方文档(`https://platform.kimi.com/docs/guide/kimi-k2-6-quickstart` 标注 "Kimi API 完全兼容 OpenAI 格式")一致,**无需新 adapter 类**。

### 3.3 测试

- **`backend/tests/test_llm_adapter.py`** 增 `test_create_adapter_kimi`:验证 `create_adapter("kimi-k2.6", "test-key")` 返回 `MoonshotAdapter`(不打真接口)。
- **`backend/tests/test_llm_providers.py`** 增 `test_provider_for_model_kimi`:验证 `_provider_for_model("kimi-k2.6") == "moonshot"` 且 `_env_api_key("moonshot")` 命中 `moonshot_api_key`。
- **手工冒烟**:
  1. 短篇测试小说(~5k 字)选「Pro 策划 · 限时 DS-Pro / Kimi-K2.6 扩写」方案,跑完一遍。预期 `token_logs`:Stage B/C/D 全为 `deepseek-v4-pro` 且 `is_fallback=false`,Stage E 全为 `kimi-k2.6` 且 `is_fallback=false`。
  2. 临时把 `api_credentials` 表中 deepseek 的 key 改无效,再跑一遍,预期 B/CD 段 fallback 自动切到 `moonshot-v1-128k`,任务能跑完。

### 3.4 回滚

折扣结束当天:
```sql
UPDATE model_plans
   SET is_active = false
 WHERE plan_name = 'Pro 策划 · 限时 DS-Pro / Kimi-K2.6 扩写';
```
- 前端方案选择列表中此条目消失,新任务无法选择。
- 老任务 `model_plan_id` 仍指向此行,run_no retry 行为不受影响。
- 代码侧 `kimi` 前缀识别保留,后续若再用 Kimi 模型也无需重新改。

## 4. 成本预期

单本 60 章中篇任务(各段主力命中、无 fallback)的粗略花费:

| 阶段 | 输入 token | 输出 token | 主力模型 | 单价(¥/M tok)输入 / 输出 | 本段花费 |
|---|---|---|---|---|---|
| B(20 切片) | 100k | 20k | deepseek-v4-pro(75%折后) | 3.15 / 6.30 | ¥0.45 |
| CD(2+60 调用) | 600k | 120k | deepseek-v4-pro(75%折后) | 3.15 / 6.30 | ¥2.65 |
| E(60 章 × ~6% regen) | 380k | 250k | kimi-k2.6 | 6.50 / 27.00 | ¥9.22 |
| **合计** | | | | | **~¥12.3 / 任务** |

汇率取 ¥7/$,DS-Pro 折扣后 input ¥3.15/M、output ¥6.30/M;Kimi K2.6 input(cache miss) ¥6.5/M、output ¥27/M。Stage E 按 Moonshot 系列历史观察的 ~6% regen 率估算 token 倍数。

**对比基准**:
| 方案 | 单任务估算 | 备注 |
|---|---|---|
| `DS V4 高质 · Pro 主力`(active) | ~¥8.9 | Stage E DS-Pro regen 131% 导致 token 浪费 |
| `混合最优 · DS 策划 + Moonshot 扩写`(active) | ~¥8(粗估) | 用旧 Moonshot 128k,Stage B 走 flash |
| **本方案** | **~¥12.3** | Stage B 升 Pro + Stage E 升 Kimi,贵 ~¥3–4 |

**折扣结束影响**:DS-Pro 价格回升 4×(input ¥12.6 / output ¥25.2),本方案任务费用涨到 **~¥21+**。**必须回滚**。

Fallback 触发时全部走 moonshot-v1-128k,该 SKU 单价显著高于 Kimi K2.6,但 fallback 命中率应 < 5%,影响可忽略。

## 5. 风险

- **Kimi K2.6 在 Stage E 的实际 regen 率未实测**:估算用了 Moonshot 系列的 ~6%,但 K2.6 是新一代模型,行为未必一致。**首周需要每日跑 `stage_e_regen_monitor.sql` 观察**,若 regen > 15% 需要重新评估。
- **DS-Pro 在 Stage D 的冗长输出**:已有 `stage_d.py:362-368` 截断防御覆盖,本方案不引入新风险。
- **fallback 风格突变**:DS-Pro 与 moonshot-v1-128k 中文风格差异。fallback 触发率 < 5%,影响有限。
- **kimi-k2.6 ID 漂移**:Kimi 偶有改名(K2.5 / K2-thinking 多变体并存)。若官方下线 `kimi-k2.6`,Stage E 主力直接报错。监控建议:在 `model_health` 表加 Kimi 的 health check(后续工单,不在本次范围)。
- **忘记回滚**:折扣到期后若未 deactivate,单任务成本上涨近 2 倍。`plan_name` 中已包含「限时」字样作为提示,运维 wiki 应记录截止日期(由用户填入,本设计不写死)。

## 6. 实施步骤(给后续 plan / impl 用)

按依赖顺序:

1. 改 `backend/app/llm/adapter.py`:`_PROVIDER_MAP` 增 `"kimi": "moonshot"`。
2. 改 `backend/app/worker/stages/stage_b.py`:`_provider_for_model` 增 `kimi` 分支。
3. 加测试:`test_llm_adapter.py` 增 `test_create_adapter_kimi`,`test_llm_providers.py` 增 `test_provider_for_model_kimi`。
4. 新建 `backend/scripts/seed_model_plans_pro_kimi.sql`:幂等 INSERT(参照 `seed_model_plans_deepseek_moonshot.sql` 模式)。
5. 通过 `docker compose exec postgres psql -U novel -d novel_analyzer -f /scripts/seed_model_plans_pro_kimi.sql` 应用(或从 host 重定向),前端确认下拉中出现新条目。
6. 跑短篇冒烟(主力命中 + 强制 DS-key 失效触发 fallback 各一次)。
7. `CHANGELOG.md` 顶部加一行,记录上线与回滚指令。
