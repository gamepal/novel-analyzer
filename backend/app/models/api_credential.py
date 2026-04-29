from datetime import datetime

from sqlalchemy import DateTime, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ApiCredential(Base):
    """Admin-managed override for provider API keys.

    A row here takes precedence over the corresponding env-var fallback
    exposed by ``app.config.settings``. Having no row means "use the env
    var" — deleting the row thus falls back to deploy-time configuration.
    """
    __tablename__ = "api_credentials"

    # 'anthropic' | 'gemini' | 'moonshot'
    provider: Mapped[str] = mapped_column(String(32), primary_key=True)
    api_key: Mapped[str] = mapped_column(Text, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=datetime.utcnow,
        onupdate=datetime.utcnow,
    )
