"""add failure_reason to tasks

Revision ID: 9b2d80f4a315
Revises: 8a1c5f0d2e10
Create Date: 2026-04-23 03:40:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "9b2d80f4a315"
down_revision: Union[str, None] = "8a1c5f0d2e10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "tasks",
        sa.Column("failure_reason", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("tasks", "failure_reason")
