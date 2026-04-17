import uuid
from datetime import datetime, timezone

from sqlalchemy import ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class TaskAnalysis(Base):
    __tablename__ = "task_analyses"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tasks.id"), unique=True, nullable=False
    )
    style_analysis: Mapped[str] = mapped_column(Text, nullable=False)
    story_framework: Mapped[str] = mapped_column(Text, nullable=False)
    char_network: Mapped[str] = mapped_column(Text, nullable=False)
    world_settings: Mapped[str] = mapped_column(Text, nullable=False)
    main_plots: Mapped[str] = mapped_column(Text, nullable=False)
    stage_division: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        nullable=False, default=lambda: datetime.now(timezone.utc)
    )
