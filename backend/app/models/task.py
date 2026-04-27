import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.enums import TaskStatus, Tier


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    word_count: Mapped[int] = mapped_column(Integer, nullable=False)
    original_chapter_count: Mapped[int] = mapped_column(Integer, nullable=False)
    tier: Mapped[Tier] = mapped_column(String(20), nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id"), nullable=False
    )
    model_plan_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("model_plans.id"), nullable=False
    )
    run_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[TaskStatus] = mapped_column(
        String(30), nullable=False, default=TaskStatus.UPLOADED
    )
    e_group_done: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Populated by workers on terminal failure; used by the auto-retry sweeper
    # to decide which stage to resume from without wiping generated data.
    failed_at_stage: Mapped[Optional[str]] = mapped_column(
        String(1), nullable=True
    )
    auto_retry_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0
    )
    next_auto_retry_at: Mapped[Optional[datetime]] = mapped_column(nullable=True)
    # Short human-readable reason for the most recent terminal failure.
    # Populated by mark_task_failed; cleared on manual retry / success.
    failure_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    completed_at: Mapped[Optional[datetime]] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        nullable=False, default=datetime.utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )
