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
--
-- 注意:回滚 SQL 通过 plan_name 定位行,而 model_plans.plan_name 当前
-- **没有 UNIQUE 约束**(见 backend/app/models/model_plan.py)。本文件
-- 的 WHERE NOT EXISTS 阻止了本脚本造成的重复插入,但如果同名行被其
-- 它途径(例如手动 SQL 或并行迁移)写入,UPDATE 会一并 deactivate
-- 所有匹配行。当前所有 ModelPlan 行均来自 seed_model_plans*.sql,
-- 该风险为零;但若后续允许程序化创建方案,应同步给 plan_name 加
-- UNIQUE 约束的 Alembic 迁移。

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
