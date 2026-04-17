import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ModelPlan(Base):
    __tablename__ = "model_plans"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    plan_name: Mapped[str] = mapped_column(String(100), nullable=False)
    stage_b_primary: Mapped[str] = mapped_column(String(100), nullable=False)
    stage_b_fallback: Mapped[str] = mapped_column(String(100), nullable=False)
    stage_cd_primary: Mapped[str] = mapped_column(String(100), nullable=False)
    stage_cd_fallback: Mapped[str] = mapped_column(String(100), nullable=False)
    stage_e_primary: Mapped[str] = mapped_column(String(100), nullable=False)
    stage_e_fallback: Mapped[str] = mapped_column(String(100), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
