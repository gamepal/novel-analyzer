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
