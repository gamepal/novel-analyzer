from datetime import datetime
from typing import Optional

from sqlalchemy import Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ModelHealth(Base):
    """Most-recent health probe result for a given LLM model name.

    Rows are upserted by ``app.worker.model_health.model_health_sweeper`` on a
    periodic schedule; the admin UI reads them to surface outages.
    """
    __tablename__ = "model_health"

    model_name: Mapped[str] = mapped_column(String(100), primary_key=True)
    checked_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    is_ok: Mapped[bool] = mapped_column(Boolean, nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    latency_ms: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
