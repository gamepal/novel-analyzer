-- 出厂重置:清空所有 task 数据 + 所有 model_plans + 文本切片缓存 + 模型探针结果。
--
-- 保留:users / api_credentials / audit_logs / alembic_version 以及代码、配置、
-- 镜像、.env。Session 在 Redis 不在 DB,所以 users 表保留不影响登录,但用户
-- 仍会因 stack 重启 / Redis stream 清理而需要重新登录(已知副作用)。
--
-- 详见 docs/superpowers/specs/2026-05-14-kimi-ds-only-reset-design.md。
--
-- 幂等:TRUNCATE 对空表也安全;再次执行不会出错。

-- 按 FK 依赖逆序 TRUNCATE。先清子表,再清父表。
-- tasks 加 CASCADE 兜底,防止将来引入新子表时漏列。
TRUNCATE TABLE token_logs;
TRUNCATE TABLE chapter_versions;
TRUNCATE TABLE beat_sheets;
TRUNCATE TABLE node_cards;
TRUNCATE TABLE global_constants;
TRUNCATE TABLE task_analyses;
TRUNCATE TABLE tasks CASCADE;
TRUNCATE TABLE model_plans;
TRUNCATE TABLE slice_units;
TRUNCATE TABLE model_health;
