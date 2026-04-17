import uuid
from datetime import datetime

from pydantic import BaseModel


class ChapterSummary(BaseModel):
    chapter: int
    title: str | None
    word_count: int | None
    status: str
    flag_reason: list[str]
    is_active: bool
    version: int
    model_config = {"from_attributes": True}


class ChapterVersionResponse(BaseModel):
    id: uuid.UUID
    chapter: int
    version: int
    content: str | None
    word_count: int | None
    status: str
    flag_reason: list[str]
    is_active: bool
    created_by: str | None
    created_at: datetime
    model_config = {"from_attributes": True}
