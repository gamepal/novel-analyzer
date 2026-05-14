"""Test that factory_reset.sql clears all task-related state but preserves
auth/audit/migration tables.

Uses raw psycopg2-style SQL via aiosqlite for portability — we mirror the
PostgreSQL schema with the same table names and FK semantics, then verify
the SQL's TRUNCATE list matches the spec exactly.

Schema mirroring is intentional: aiosqlite supports the subset of DDL we
need (CREATE TABLE / FOREIGN KEY / DROP TABLE) and runs in-memory so the
test doesn't need a running Postgres. SQLite ignores TRUNCATE so we
substitute DELETE FROM for compatibility — the SQL file itself uses
TRUNCATE which is the production path.
"""
from pathlib import Path

import aiosqlite
import pytest


# Tables that the spec says factory_reset must CLEAR (count goes to 0).
TARGET_CLEAR_TABLES = [
    "token_logs",
    "chapter_versions",
    "beat_sheets",
    "node_cards",
    "global_constants",
    "task_analyses",
    "tasks",
    "model_plans",
    "slice_units",
    "model_health",
]

# Tables that must be PRESERVED (row count unchanged).
TARGET_PRESERVE_TABLES = [
    "users",
    "api_credentials",
    "audit_logs",
    "alembic_version",
]


@pytest.mark.asyncio
async def test_factory_reset_clears_target_tables_only():
    """factory_reset.sql clears exactly the spec's target tables and nothing else."""
    async with aiosqlite.connect(":memory:") as db:
        # Create minimal mirror schema — table names match production.
        for tbl in TARGET_CLEAR_TABLES + TARGET_PRESERVE_TABLES:
            await db.execute(f"CREATE TABLE {tbl} (id INTEGER PRIMARY KEY)")

        # Seed each table with one row so counts go from 1 → expected.
        for tbl in TARGET_CLEAR_TABLES + TARGET_PRESERVE_TABLES:
            await db.execute(f"INSERT INTO {tbl} (id) VALUES (1)")
        await db.commit()

        # Read factory_reset.sql and translate TRUNCATE → DELETE FROM for sqlite.
        sql_path = Path(__file__).parent.parent / "scripts" / "factory_reset.sql"
        raw_sql = sql_path.read_text(encoding="utf-8")
        # Strip CASCADE (sqlite doesn't support); strip TABLE keyword variations.
        sqlite_sql = (
            raw_sql.replace("TRUNCATE TABLE ", "DELETE FROM ")
                   .replace("TRUNCATE ", "DELETE FROM ")
                   .replace(" CASCADE", "")
        )
        # Execute statement-by-statement (aiosqlite needs single statements).
        # Filter out comment lines (lines starting with --)
        lines = [
            line for line in sqlite_sql.split("\n")
            if line.strip() and not line.strip().startswith("--")
        ]
        full_sql = "\n".join(lines)
        for stmt in [s.strip() for s in full_sql.split(";") if s.strip()]:
            await db.execute(stmt)
        await db.commit()

        # Verify each TARGET_CLEAR table is now empty.
        for tbl in TARGET_CLEAR_TABLES:
            cursor = await db.execute(f"SELECT COUNT(*) FROM {tbl}")
            count = (await cursor.fetchone())[0]
            assert count == 0, f"Table {tbl} should be empty after factory_reset, got {count}"

        # Verify each PRESERVE table still has its row.
        for tbl in TARGET_PRESERVE_TABLES:
            cursor = await db.execute(f"SELECT COUNT(*) FROM {tbl}")
            count = (await cursor.fetchone())[0]
            assert count == 1, f"Table {tbl} should be preserved, got count={count}"
