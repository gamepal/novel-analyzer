INSERT INTO model_plans (
    id, plan_name,
    stage_b_primary, stage_b_fallback,
    stage_cd_primary, stage_cd_fallback,
    stage_e_primary, stage_e_fallback,
    is_active, created_at, updated_at
) VALUES
  (gen_random_uuid(), 'Gemini Pro 高质 · Claude 兜底',
     'gemini-2.5-pro',           'claude-sonnet-4-20250514',
     'gemini-2.5-pro',           'claude-sonnet-4-20250514',
     'gemini-2.5-pro',           'claude-sonnet-4-20250514',
     true, NOW(), NOW()),
  (gen_random_uuid(), '混合最优 · 各阶段择优',
     'claude-sonnet-4-20250514', 'moonshot-v1-128k',
     'gemini-2.5-pro',           'moonshot-v1-128k',
     'claude-sonnet-4-20250514', 'moonshot-v1-128k',
     true, NOW(), NOW()),
  (gen_random_uuid(), '超高质 · 全 Claude Opus',
     'claude-opus-4-20250514',   'claude-sonnet-4-20250514',
     'claude-opus-4-20250514',   'claude-sonnet-4-20250514',
     'claude-opus-4-20250514',   'claude-sonnet-4-20250514',
     true, NOW(), NOW());
