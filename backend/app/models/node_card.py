import uuid
from datetime import datetime, timezone

from sqlalchemy import ForeignKey, Integer, JSON, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.enums import NodeCardQuality

# JSONB for PostgreSQL, falls back to JSON for SQLite (tests)
_JSONB = JSON().with_variant(JSONB(), "postgresql")


class NodeCard(Base):
    __tablename__ = "node_cards"
    __table_args__ = (UniqueConstraint("task_id", "slice_id", name="uq_node_card_task_slice"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    slice_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("slice_units.id"), nullable=False
    )
    task_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tasks.id"), nullable=False
    )
    quality: Mapped[NodeCardQuality] = mapped_column(
        String(20), nullable=False, default=NodeCardQuality.NORMAL
    )
    content_json: Mapped[dict] = mapped_column(_JSONB, nullable=False)
    seq_order: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        nullable=False, default=lambda: datetime.now(timezone.utc)
    )
