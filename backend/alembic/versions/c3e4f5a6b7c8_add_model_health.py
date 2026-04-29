"""add model_health table

Revision ID: c3e4f5a6b7c8
Revises: 9b2d80f4a315
Create Date: 2026-04-23 04:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c3e4f5a6b7c8"
down_revision: Union[str, None] = "9b2d80f4a315"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "model_health",
        sa.Column("model_name", sa.String(length=100), primary_key=True),
        sa.Column("checked_at", sa.DateTime(), nullable=False),
        sa.Column("is_ok", sa.Boolean(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("model_health")
