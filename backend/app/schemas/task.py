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
    updated_at: datetime
    failed_at_stage: str | None = None
    auto_retry_count: int = 0
    next_auto_retry_at: datetime | None = None
    failure_reason: str | None = None
    model_plan_id: uuid.UUID | None = None
    tokens_used: int | None = None
    tokens_cap: int | None = None
    flagged_count: int | None = None
    degraded_cards: int | None = None
    consistency_flags: int | None = None
    # Sum of len(content) across active ChapterVersions for this task — i.e.
    # the total Chinese-character count of the generated outline. None when
    # nothing has been generated yet.
    output_word_count: int | None = None
    # Count of active ChapterVersions for the task (0–60). Always populated;
    # 0 when stage E hasn't produced anything yet.
    chapters_completed: int | None = None
    # Display name of the assigned ModelPlan (joined for the response so the
    # UI doesn't need a second admin-only round-trip just to resolve a UUID).
    model_plan_name: str | None = None
    model_config = {"from_attributes": True}


class TaskListResponse(BaseModel):
    tasks: list[TaskResponse]
    total: int
    page: int
    page_size: int
