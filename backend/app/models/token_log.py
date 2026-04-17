import uuid
from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import Boolean, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.enums import TokenLogStage


class TokenLog(Base):
    __tablename__ = "token_logs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tasks.id"), nullable=False
    )
    run_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    stage: Mapped[TokenLogStage] = mapped_column(String(5), nullable=False)
    model_name: Mapped[str] = mapped_column(String(64), nullable=False)
    estimated_input_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    estimated_output_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_fallback: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    request_id: Mapped[str] = mapped_column(String(64), nullable=False)
    is_success: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        nullable=False, default=lambda: datetime.now(timezone.utc)
    )
