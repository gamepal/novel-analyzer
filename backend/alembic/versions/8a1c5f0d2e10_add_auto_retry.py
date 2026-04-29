"""add auto-retry fields to tasks

Revision ID: 8a1c5f0d2e10
Revises: 074ed46bb834
Create Date: 2026-04-23 02:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "8a1c5f0d2e10"
down_revision: Union[str, None] = "074ed46bb834"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "tasks",
        sa.Column("failed_at_stage", sa.String(length=1), nullable=True),
    )
    op.add_column(
        "tasks",
        sa.Column(
            "auto_retry_count",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )
    op.add_column(
        "tasks",
        sa.Column("next_auto_retry_at", sa.DateTime(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("tasks", "next_auto_retry_at")
    op.drop_column("tasks", "auto_retry_count")
    op.drop_column("tasks", "failed_at_stage")
