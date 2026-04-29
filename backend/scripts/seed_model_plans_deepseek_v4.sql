-- Three DeepSeek-V4 based plans covering pure-DeepSeek fast/quality profiles
-- plus a mixed Claude + DeepSeek layout. Model identifiers follow the
-- deepseek-* prefix that app.llm.adapter._detect_provider routes to the
-- DeepSeekAdapter, so any new DeepSeek-V4 SKU slotted here works without
-- code changes. Docs: https://api-docs.deepseek.com/
INSERT INTO model_plans (
    id, plan_name,
    stage_b_primary, stage_b_fallback,
    stage_cd_primary, stage_cd_fallback,
    stage_e_primary, stage_e_fallback,
    is_active, created_at, updated_at
) VALUES
  -- Plan 1: all-DeepSeek, quality-leaning. Flash takes Stage B's many
  -- parallel slice calls (cheap/fast); Pro drives reasoning-heavy C/D and
  -- the long E chapter writes.
  (gen_random_uuid(), 'DeepSeek V4 高质 · Pro 主力',
     'deepseek-v4-flash',         'deepseek-v4-pro',
     'deepseek-v4-pro',           'deepseek-v4-flash',
     'deepseek-v4-pro',           'deepseek-v4-flash',
     true, NOW(), NOW()),

  -- Plan 2: all-DeepSeek, cost-leaning. Flash everywhere, Pro only as
  -- fallback when Flash trips a retryable error.
  (gen_random_uuid(), 'DeepSeek V4 经济 · Flash 全程',
     'deepseek-v4-flash',         'deepseek-v4-pro',
     'deepseek-v4-flash',         'deepseek-v4-pro',
     'deepseek-v4-flash',         'deepseek-v4-pro',
     true, NOW(), NOW()),

  -- Plan 3: mixed providers — Claude Sonnet owns the planning-critical
  -- C/D stages (skeleton + beat sheet benefit from Anthropic's long
  -- context and instruction adherence); DeepSeek-V4-Pro handles Stage E
  -- chapter expansion at a much lower cost. Claude is the cross-provider
  -- fallback so a DeepSeek outage doesn't wedge the run.
  (gen_random_uuid(), 'DeepSeek V4 + Claude 混合 · 策划 Claude / 扩写 DeepSeek',
     'deepseek-v4-flash',         'claude-sonnet-4-20250514',
     'claude-sonnet-4-20250514',  'deepseek-v4-pro',
     'deepseek-v4-pro',           'claude-sonnet-4-20250514',
     true, NOW(), NOW());
