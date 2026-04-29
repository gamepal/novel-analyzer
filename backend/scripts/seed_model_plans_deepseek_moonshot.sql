-- DeepSeek-V4 + Moonshot model plans — evidence-based curation.
--
-- Selection rule (informed by stage_e_regen_monitor.sql output):
--   * Stage E primary MUST be a Moonshot SKU. The DeepSeek-V4 SKUs trip
--     the [_MIN_CHAPTER_CHARS, _MAX_CHAPTER_CHARS] hard window on virtually
--     every chapter — measured regen rate ~125% (deepseek-v4-pro) and
--     ~150% (deepseek-v4-flash), versus ~6% for moonshot-v1-128k. Putting
--     DS-V4 on Stage E wastes 50%+ of output tokens on length retries.
--   * Stage E fallback MUST also be a Moonshot SKU. DS as fallback would
--     just inherit the regen storm whenever Moonshot blips.
--   * DS-V4 is fine where length isn't constrained: Stage B (parallel
--     slice calls, short prompts) and Stage C/D (JSON output bounded by
--     max_tokens). DS-Pro's reasoning is stronger than DS-Flash here, so
--     it owns C/D in mixed plans.
--
-- All four SKUs (deepseek-v4-flash, deepseek-v4-pro, moonshot-v1-32k,
-- moonshot-v1-128k) are health-probe verified. Moonshot routes through
-- ``MOONSHOT_BASE_URL`` (defaults to api.moonshot.cn; current deployment
-- uses api.moonshot.ai for the international tenant key). DeepSeek routes
-- through DeepSeekAdapter via the deepseek-* prefix.
--
-- Idempotent: WHERE NOT EXISTS skips already-seeded rows on re-run.

-- ---------------------------------------------------------------------------
-- 1. Insert any new plans missing from the DB.
-- ---------------------------------------------------------------------------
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
    -- Pure Moonshot, quality-leaning. 128K everywhere with 32K as the
    -- same-tenant fallback. Use when input cards may be large enough to
    -- benefit from 128K headroom.
    ('Moonshot 高质 · 128K 全程',
     'moonshot-v1-128k',  'moonshot-v1-32k',
     'moonshot-v1-128k',  'moonshot-v1-32k',
     'moonshot-v1-128k',  'moonshot-v1-32k'),

    -- Pure Moonshot, cost-leaning. 32K runs the cheap stages (B's parallel
    -- slice calls, C/D's bounded JSON). Stage E stays on 128K because
    -- chapter prose + cards + 1100-char output benefits from headroom.
    ('Moonshot 经济 · 32K 主力 / 128K 长文',
     'moonshot-v1-32k',   'moonshot-v1-128k',
     'moonshot-v1-32k',   'moonshot-v1-128k',
     'moonshot-v1-128k',  'moonshot-v1-32k'),

    -- Best of both vendors at each stage's strength: DS-Flash for the
    -- many cheap parallel B calls, DS-Pro for reasoning-heavy C/D JSON,
    -- Moonshot-128K for the length-sensitive Stage E. Stage E fallback
    -- stays in Moonshot family — DS would inherit the regen problem.
    ('混合最优 · DS 策划 + Moonshot 扩写',
     'deepseek-v4-flash', 'moonshot-v1-32k',
     'deepseek-v4-pro',   'moonshot-v1-128k',
     'moonshot-v1-128k',  'moonshot-v1-32k'),

    -- Cross-vendor robustness: Moonshot primary everywhere with DS
    -- fallback for B/C/D. Stage E fallback intentionally stays Moonshot —
    -- Stage E length adherence on DS is too poor to use even as fallback.
    ('跨厂商兜底 · Moonshot 主力 / DS 兜底（E 除外）',
     'moonshot-v1-32k',   'deepseek-v4-flash',
     'moonshot-v1-128k',  'deepseek-v4-pro',
     'moonshot-v1-128k',  'moonshot-v1-32k'),

    -- Cheapest viable plan. DS-Flash for both B and C/D (acceptable for
    -- short JSON output), Moonshot-32K for Stage E (smallest model whose
    -- length adherence is still in the safe zone; 128K is the same-vendor
    -- fallback if 32K starts producing flagged output).
    ('极致经济 · DS-Flash 切片+策划 / Moonshot 32K 扩写',
     'deepseek-v4-flash', 'moonshot-v1-32k',
     'deepseek-v4-flash', 'moonshot-v1-32k',
     'moonshot-v1-32k',   'moonshot-v1-128k')
) AS v(
    plan_name,
    stage_b_primary,  stage_b_fallback,
    stage_cd_primary, stage_cd_fallback,
    stage_e_primary,  stage_e_fallback
)
WHERE NOT EXISTS (
    SELECT 1 FROM model_plans m WHERE m.plan_name = v.plan_name
);

-- ---------------------------------------------------------------------------
-- 2. Deactivate (without deleting) plans that put DeepSeek-V4 on Stage E
-- as either primary or fallback. Rows kept so historical
-- ``task.model_plan_id`` references stay valid.
-- ---------------------------------------------------------------------------
UPDATE model_plans
SET is_active = false, updated_at = NOW()
WHERE is_active = true
  AND (stage_e_primary  LIKE 'deepseek%'
    OR stage_e_fallback LIKE 'deepseek%');
