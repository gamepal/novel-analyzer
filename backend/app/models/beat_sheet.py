import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, ForeignKey, Integer, JSON, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base

# JSONB for PostgreSQL, falls back to JSON for SQLite (tests)
_JSONB = JSON().with_variant(JSONB(), "postgresql")


class BeatSheet(Base):
    __tablename__ = "beat_sheets"
    __table_args__ = (UniqueConstraint("task_id", "chapter", name="uq_beat_sheet_task_chapter"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tasks.id"), nullable=False
    )
    chapter: Mapped[int] = mapped_column(Integer, nullable=False)
    goal: Mapped[str] = mapped_column(String(100), nullable=False)
    input_state: Mapped[str] = mapped_column(String(150), nullable=False)
    output_state: Mapped[str] = mapped_column(String(150), nullable=False)
    title: Mapped[str] = mapped_column(String(60), nullable=False)
    source_node_card_ids: Mapped[dict] = mapped_column(_JSONB, nullable=False)
    consistency_flag: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_placeholder: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        nullable=False, default=lambda: datetime.now(timezone.utc)
    )
