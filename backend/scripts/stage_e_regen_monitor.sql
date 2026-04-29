-- Stage E length-regen monitoring.
--
-- Stage E (chapter expansion) re-runs an LLM call when the produced
-- chapter falls outside the [_MIN_CHAPTER_CHARS, _MAX_CHAPTER_CHARS]
-- hard window (see app/worker/stages/stage_e.py). Each retry incurs a
-- full chapter's worth of input + output tokens, so a model with a
-- consistently high regen rate is BOTH spending more money AND making
-- task wall-clock longer.
--
-- This script reports per-model regen rate so operators can spot when a
-- model's length adherence has degraded and consider switching the
-- ``stage_e_primary`` of the affected model plan, or strengthening the
-- prompt's length directive for that model specifically.
--
-- Each row in token_logs corresponds to ONE LLM call. retry_count is the
-- attempt index (0 = first try, 1+ = regen attempt). A chapter that
-- needed a regen produces 2+ rows for the same task/run/stage with
-- retry_count = 0, 1, [2].

SELECT
    model_name,
    COUNT(*) FILTER (WHERE retry_count = 0)        AS chapters_attempted,
    COUNT(*) FILTER (WHERE retry_count > 0)        AS regen_calls,
    -- Among first-try calls (chapter starts), how many ended up needing
    -- one or more regen attempts. Approximate by counting unique calls
    -- with retry_count > 0 — over-counts only if a single chapter took
    -- multiple regens (which is bounded to 2 by _MAX_LENGTH_REGEN_ATTEMPTS).
    ROUND(
        (COUNT(*) FILTER (WHERE retry_count > 0))::numeric
        / NULLIF(COUNT(*) FILTER (WHERE retry_count = 0), 0)
        * 100,
        1
    ) AS regen_pct,
    SUM(estimated_input_tokens)                    AS in_tok,
    SUM(estimated_output_tokens)                   AS out_tok,
    -- Token cost of regens specifically — what you'd save by dropping the
    -- regen rate to zero.
    SUM(estimated_input_tokens) FILTER (WHERE retry_count > 0)
        + SUM(estimated_output_tokens) FILTER (WHERE retry_count > 0)
        AS wasted_tok_on_regen,
    COUNT(*) FILTER (WHERE is_fallback = true)     AS fallback_calls,
    COUNT(*) FILTER (WHERE is_success = false)     AS hard_failures
FROM token_logs
WHERE stage = 'E'
GROUP BY model_name
ORDER BY regen_pct DESC NULLS LAST, chapters_attempted DESC;

-- To watch a single model over time (e.g., 'deepseek-v4-flash'):
--   SELECT date_trunc('hour', logged_at) AS hr,
--          COUNT(*) FILTER (WHERE retry_count > 0)::float
--          / NULLIF(COUNT(*) FILTER (WHERE retry_count = 0), 0) AS regen_rate
--   FROM token_logs
--   WHERE stage = 'E' AND model_name = 'deepseek-v4-flash'
--   GROUP BY 1 ORDER BY 1;
