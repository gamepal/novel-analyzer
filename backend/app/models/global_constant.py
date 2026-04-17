import uuid
from datetime import datetime, timezone

from sqlalchemy import ForeignKey, JSON
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

# JSONB for PostgreSQL, falls back to JSON for SQLite (tests)
_JSONB = JSON().with_variant(JSONB(), "postgresql")


class GlobalConstant(Base):
    __tablename__ = "global_constants"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tasks.id"), unique=True, nullable=False
    )
    char_whitelist: Mapped[dict] = mapped_column(_JSONB, nullable=False)
    power_keywords: Mapped[dict] = mapped_column(_JSONB, nullable=False)
    villain_summary: Mapped[dict] = mapped_column(_JSONB, nullable=False)
    world_settings: Mapped[dict] = mapped_column(_JSONB, nullable=False)
    name_blacklist: Mapped[dict] = mapped_column(_JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        nullable=False, default=lambda: datetime.now(timezone.utc)
    )
