"""add api_credentials table

Revision ID: d5f7e8a9b0c1
Revises: c3e4f5a6b7c8
Create Date: 2026-04-23 05:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d5f7e8a9b0c1"
down_revision: Union[str, None] = "c3e4f5a6b7c8"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "api_credentials",
        sa.Column("provider", sa.String(length=32), primary_key=True),
        sa.Column("api_key", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("api_credentials")
