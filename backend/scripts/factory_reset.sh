#!/usr/bin/env bash
# Factory reset orchestrator.
#
# Runs an interactive sequence:
#   1. Print warning + show what will be cleared (table row counts, file counts).
#   2. Require user to type RESET to confirm.
#   3. pg_dump full DB to ./backups/factory_reset_pre_<UTC>.sql.gz — abort on failure.
#   4. Apply factory_reset.sql to clear DB tables.
#   5. XTRIM novel:pipeline MAXLEN 0 — clear pending stream messages.
#   6. rm -f /app/uploads/*.txt (inside the api container).
#   7. Apply seed_model_plans_kimi_ds_only.sql.
#
# Usage (from project root):
#   bash backend/scripts/factory_reset.sh
#
# Designed for the project's docker compose layout:
#   - postgres service named "postgres", db=novel_analyzer, user=novel
#   - redis service named "redis"
#   - api service named "api" with /app/uploads as the upload mount
#
# Safety:
#   - set -euo pipefail: any failure aborts before cascading damage.
#   - pg_dump required to succeed before any destructive step.
#   - No --yes / -y bypass — always interactive.

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$PROJECT_ROOT"

BACKUP_DIR="$PROJECT_ROOT/backups"
TIMESTAMP="$(date -u +%Y%m%d-%H%M%SZ)"
BACKUP_FILE="$BACKUP_DIR/factory_reset_pre_${TIMESTAMP}.sql.gz"

# ----- Step 1: Show what will be cleared -----------------------------------

echo "╔══════════════════════════════════════════════════════════════════════╗"
echo "║  FACTORY RESET — IRREVERSIBLE                                        ║"
echo "╚══════════════════════════════════════════════════════════════════════╝"
echo ""
echo "Will CLEAR the following tables (TRUNCATE):"
echo "  token_logs, chapter_versions, beat_sheets, node_cards,"
echo "  global_constants, task_analyses, tasks, model_plans,"
echo "  slice_units, model_health"
echo ""
echo "Will CLEAR the following:"
echo "  Redis stream 'novel:pipeline'"
echo "  uploads/*.txt on disk"
echo ""
echo "Will PRESERVE: users, api_credentials, audit_logs, alembic_version"
echo ""

echo "Current row counts (sample):"
docker compose exec -T postgres psql -U novel -d novel_analyzer -c "
SELECT 'tasks' AS table, COUNT(*) AS rows FROM tasks
UNION ALL SELECT 'model_plans', COUNT(*) FROM model_plans
UNION ALL SELECT 'chapter_versions', COUNT(*) FROM chapter_versions
UNION ALL SELECT 'token_logs', COUNT(*) FROM token_logs
UNION ALL SELECT 'users', COUNT(*) FROM users
UNION ALL SELECT 'api_credentials', COUNT(*) FROM api_credentials;
" || { echo "ERROR: psql query failed — is the stack running?"; exit 1; }

UPLOAD_COUNT="$(docker compose exec -T api sh -c 'ls /app/uploads/*.txt 2>/dev/null | wc -l' | tr -d '[:space:]')"
echo ""
echo "uploads/*.txt file count: $UPLOAD_COUNT"
echo ""

# ----- Step 2: Require RESET confirmation ----------------------------------

read -r -p "Type 'RESET' (uppercase) to proceed, anything else aborts: " CONFIRM
if [ "$CONFIRM" != "RESET" ]; then
    echo "Aborted. No changes made."
    exit 0
fi

# ----- Step 3: Backup ------------------------------------------------------

mkdir -p "$BACKUP_DIR"
echo ""
echo "→ Backing up DB to $BACKUP_FILE …"
docker compose exec -T postgres pg_dump -U novel -d novel_analyzer | gzip > "$BACKUP_FILE"
if [ ! -s "$BACKUP_FILE" ]; then
    echo "ERROR: backup file is empty. Aborting before any destructive operation."
    exit 1
fi
BACKUP_SIZE="$(du -h "$BACKUP_FILE" | cut -f1)"
echo "  ✓ backup saved ($BACKUP_SIZE)"

# ----- Step 4: Apply factory_reset.sql -------------------------------------

echo ""
echo "→ Applying factory_reset.sql …"
docker compose exec -T postgres psql -U novel -d novel_analyzer < backend/scripts/factory_reset.sql
echo "  ✓ tables truncated"

# ----- Step 5: Clear Redis stream ------------------------------------------

echo ""
echo "→ Clearing Redis stream 'novel:pipeline' …"
docker compose exec -T redis redis-cli XTRIM novel:pipeline MAXLEN 0
echo "  ✓ stream trimmed"

# ----- Step 6: Remove uploaded files ---------------------------------------

echo ""
echo "→ Removing uploads/*.txt …"
docker compose exec -T api sh -c 'rm -f /app/uploads/*.txt'
REMAINING="$(docker compose exec -T api sh -c 'ls /app/uploads/*.txt 2>/dev/null | wc -l' | tr -d '[:space:]')"
echo "  ✓ uploads/*.txt removed (remaining: $REMAINING)"

# ----- Step 7: Apply seed --------------------------------------------------

echo ""
echo "→ Seeding sole model plan …"
docker compose exec -T postgres psql -U novel -d novel_analyzer < backend/scripts/seed_model_plans_kimi_ds_only.sql
PLAN_COUNT="$(docker compose exec -T postgres psql -U novel -d novel_analyzer -tA -c "SELECT COUNT(*) FROM model_plans;" | tr -d '[:space:]')"
echo "  ✓ model_plans row count: $PLAN_COUNT (expected 1)"

if [ "$PLAN_COUNT" != "1" ]; then
    echo "WARNING: expected exactly 1 model_plan row, got $PLAN_COUNT. Inspect manually."
    exit 1
fi

# ----- Done ----------------------------------------------------------------

echo ""
echo "╔══════════════════════════════════════════════════════════════════════╗"
echo "║  FACTORY RESET COMPLETE                                              ║"
echo "╠══════════════════════════════════════════════════════════════════════╣"
echo "║  Backup:   $BACKUP_FILE"
echo "║  Sole plan: DS-Pro 策划 · Kimi-K2.6 扩写                              ║"
echo "║                                                                      ║"
echo "║  Next steps:                                                         ║"
echo "║    • Log out + log in (Redis sessions also cleared)                 ║"
echo "║    • Upload a test novel via http://localhost:8080/tasks/new        ║"
echo "╚══════════════════════════════════════════════════════════════════════╝"
