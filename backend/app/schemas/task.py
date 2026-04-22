import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.enums import TaskStatus


class TaskResponse(BaseModel):
    id: uuid.UUID
    file_name: str | None
    file_hash: str
    word_count: int | None
    original_chapter_count: int | None
    tier: str | None
    status: TaskStatus
    run_no: int
    e_group_done: int
    completed_at: datetime | None
    created_at: datetime
    model_plan_id: uuid.UUID | None = None
    tokens_used: int | None = None
    tokens_cap: int | None = None
    flagged_count: int | None = None
    degraded_cards: int | None = None
    consistency_flags: int | None = None
    model_config = {"from_attributes": True}


class TaskListResponse(BaseModel):
    tasks: list[TaskResponse]
    total: int
    page: int
    page_size: int
