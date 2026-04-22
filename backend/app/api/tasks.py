import hashlib
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Form, HTTPException, Query, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.config import settings
from app.infra.redis_client import RedisClient
from app.models.chapter_version import ChapterVersion
from app.models.enums import NodeCardQuality, TaskStatus, Tier
from app.models.node_card import NodeCard
from app.models.task import Task
from app.models.token_log import TokenLog
from app.models.user import User
from app.schemas.task import TaskListResponse, TaskResponse
from app.services.preprocessor import count_words, detect_and_decode, preprocess_text

router = APIRouter(prefix="/api/tasks", tags=["tasks"])

CHAPTER_PATTERN = re.compile(r"第[一二三四五六七八九十百千\d]+章")


async def _enrich_task_responses(
    tasks: list[Task], db: AsyncSession
) -> list[TaskResponse]:
    """Populate derived fields (tokens_used, flagged_count, degraded_cards) via
    aggregate queries instead of N+1."""
    if not tasks:
        return []
    task_ids = [t.id for t in tasks]

    # tokens_used: SUM input+output per task for the CURRENT run_no of each task.
    tokens_rows = await db.execute(
        select(
            TokenLog.task_id,
            TokenLog.run_no,
            func.coalesce(
                func.sum(TokenLog.estimated_input_tokens + TokenLog.estimated_output_tokens),
                0,
            ),
        )
        .where(TokenLog.task_id.in_(task_ids))
        .group_by(TokenLog.task_id, TokenLog.run_no)
    )
    tokens_by_task_run: dict[tuple[uuid.UUID, int], int] = {
        (row[0], row[1]): int(row[2]) for row in tokens_rows.all()
    }

    # flagged_count: count of active flagged chapter_versions per task
    flagged_rows = await db.execute(
        select(ChapterVersion.task_id, func.count())
        .where(
            ChapterVersion.task_id.in_(task_ids),
            ChapterVersion.is_active == True,  # noqa: E712
            ChapterVersion.status == "flagged",
        )
        .group_by(ChapterVersion.task_id)
    )
    flagged_by_task: dict[uuid.UUID, int] = {
        row[0]: int(row[1]) for row in flagged_rows.all()
    }

    # degraded_cards: count of node_cards with quality=DEGRADED per task
    degraded_rows = await db.execute(
        select(NodeCard.task_id, func.count())
        .where(
            NodeCard.task_id.in_(task_ids),
            NodeCard.quality == NodeCardQuality.DEGRADED,
        )
        .group_by(NodeCard.task_id)
    )
    degraded_by_task: dict[uuid.UUID, int] = {
        row[0]: int(row[1]) for row in degraded_rows.all()
    }

    responses: list[TaskResponse] = []
    for t in tasks:
        resp = TaskResponse.model_validate(t)
        resp.tokens_used = tokens_by_task_run.get((t.id, t.run_no), 0)
        resp.flagged_count = flagged_by_task.get(t.id, 0)
        resp.degraded_cards = degraded_by_task.get(t.id, 0)
        # tokens_cap：当前 Task 模型无该字段；tokens_cap 留 None，UI 会只显示消耗数。
        responses.append(resp)
    return responses


@router.post("", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
async def upload_task(
    file: UploadFile,
    model_plan_id: uuid.UUID = Form(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TaskResponse:
    # Validate file size
    data = await file.read()
    if len(data) > settings.max_file_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File too large. Max size is {settings.max_file_size_bytes} bytes.",
        )

    # Detect encoding, decode, and preprocess
    try:
        text = detect_and_decode(data)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot decode file. Supported encodings: UTF-8, GBK, GB18030.",
        )
    text = preprocess_text(text)

    # Count words
    word_count = count_words(text)
    if word_count < 5_000:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File too short. Minimum word count is 5,000, got {word_count}.",
        )
    if word_count > 1_000_000:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File too long. Maximum word count is 1,000,000, got {word_count}.",
        )

    # Determine tier
    tier = Tier.SHORT if word_count <= 50_000 else Tier.STANDARD

    # Compute SHA-256
    file_hash = hashlib.sha256(data).hexdigest()

    # Detect original chapter count
    chapters_found = CHAPTER_PATTERN.findall(text)
    original_chapter_count = len(set(chapters_found)) if chapters_found else 0

    # Save preprocessed text as UTF-8
    task_id = uuid.uuid4()
    os.makedirs(settings.upload_dir, exist_ok=True)
    file_path = os.path.join(settings.upload_dir, f"{task_id}.txt")
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(text)

    # Insert task row — fix Chinese filename encoding
    raw_name = file.filename or "upload.txt"
    file_name = raw_name
    # Multipart filenames may arrive as Latin-1; try to recover UTF-8 or GBK
    for target_enc in ["utf-8", "gbk"]:
        try:
            file_name = raw_name.encode("latin-1").decode(target_enc)
            break
        except (UnicodeDecodeError, UnicodeEncodeError):
            continue
    task = Task(
        id=task_id,
        file_hash=file_hash,
        file_name=file_name,
        word_count=word_count,
        original_chapter_count=original_chapter_count,
        tier=tier,
        user_id=current_user.id,
        model_plan_id=model_plan_id,
        run_no=1,
        status=TaskStatus.UPLOADED,
        e_group_done=0,
    )
    db.add(task)
    await db.commit()
    await db.refresh(task)

    # Publish to Redis stream stage "B"
    redis_client = RedisClient(settings.redis_url)
    await redis_client.connect()
    try:
        await redis_client.publish_stage(settings.stream_name, str(task_id), "B")
    finally:
        await redis_client.close()

    return TaskResponse.model_validate(task)


@router.get("", response_model=TaskListResponse)
async def list_tasks(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    status_filter: Optional[TaskStatus] = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TaskListResponse:
    query = select(Task).where(Task.user_id == current_user.id)
    count_query = select(func.count()).select_from(Task).where(Task.user_id == current_user.id)

    if status_filter is not None:
        query = query.where(Task.status == status_filter)
        count_query = count_query.where(Task.status == status_filter)

    total_result = await db.execute(count_query)
    total = total_result.scalar_one()

    query = query.order_by(Task.created_at.desc()).offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    tasks = result.scalars().all()

    enriched = await _enrich_task_responses(list(tasks), db)

    return TaskListResponse(
        tasks=enriched,
        total=total,
        page=page,
        page_size=page_size,
    )


class StatusCountsResponse(BaseModel):
    total: int
    running: int  # UPLOADED + PROCESSING_*
    done: int  # DONE + DONE_DEGRADED
    failed: int  # FAILED + OVERLIMIT + QUALITY_ERROR


@router.get("/stats/status-counts", response_model=StatusCountsResponse)
async def status_counts(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> StatusCountsResponse:
    """全量（非分页）按状态分桶统计当前用户的任务数。"""
    result = await db.execute(
        select(Task.status, func.count())
        .where(Task.user_id == current_user.id)
        .group_by(Task.status)
    )
    by_status: dict[str, int] = {}
    for row in result.all():
        status_val = row[0].value if hasattr(row[0], "value") else str(row[0])
        by_status[status_val] = row[1]

    running_statuses = {
        "UPLOADED",
        "PROCESSING_B", "PROCESSING_C", "PROCESSING_D", "PROCESSING_E", "PROCESSING_F",
    }
    done_statuses = {"DONE", "DONE_DEGRADED"}
    failed_statuses = {"FAILED", "OVERLIMIT", "QUALITY_ERROR"}

    total = sum(by_status.values())
    running = sum(v for k, v in by_status.items() if k in running_statuses)
    done = sum(v for k, v in by_status.items() if k in done_statuses)
    failed = sum(v for k, v in by_status.items() if k in failed_statuses)

    return StatusCountsResponse(
        total=total,
        running=running,
        done=done,
        failed=failed,
    )


class ThroughputResponse(BaseModel):
    # buckets[0] = 最早的 1 小时窗口，buckets[-1] = 当前小时窗口
    buckets: list[int]
    bucket_hours: int  # 每桶代表多少小时（当前固定 1）
    bucket_count: int  # 桶数（当前固定 15）
    window_start: datetime  # UTC
    window_end: datetime  # UTC
    today_total: int  # 当前 UTC 日期内创建的任务数
    current_hour_total: int  # 最近 1 小时创建数


@router.get("/stats/throughput", response_model=ThroughputResponse)
async def throughput_stats(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ThroughputResponse:
    """Recent-creation throughput: 15 hourly buckets ending at current UTC hour.

    Only counts the current user's tasks. Task.created_at is stored as naive UTC.
    """
    bucket_count = 15
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    # Naive UTC comparison since Task.created_at is stored naive-UTC
    now_naive = now.replace(tzinfo=None)
    window_start = now_naive - timedelta(hours=bucket_count - 1)

    result = await db.execute(
        select(Task.created_at).where(
            Task.user_id == current_user.id,
            Task.created_at >= window_start,
        )
    )
    timestamps = [row[0] for row in result.all()]

    buckets = [0] * bucket_count
    for ts in timestamps:
        delta_hours = int((ts - window_start).total_seconds() // 3600)
        if 0 <= delta_hours < bucket_count:
            buckets[delta_hours] += 1

    today_start = now_naive.replace(hour=0, minute=0, second=0, microsecond=0)
    today_total_result = await db.execute(
        select(func.count())
        .select_from(Task)
        .where(
            Task.user_id == current_user.id,
            Task.created_at >= today_start,
        )
    )
    today_total = today_total_result.scalar_one()

    current_hour_total = buckets[-1]

    return ThroughputResponse(
        buckets=buckets,
        bucket_hours=1,
        bucket_count=bucket_count,
        window_start=window_start.replace(tzinfo=timezone.utc),
        window_end=now,
        today_total=today_total,
        current_hour_total=current_hour_total,
    )


@router.get("/{task_id}", response_model=TaskResponse)
async def get_task(
    task_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> TaskResponse:
    result = await db.execute(
        select(Task).where(Task.id == task_id, Task.user_id == current_user.id)
    )
    task = result.scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    enriched = await _enrich_task_responses([task], db)
    return enriched[0]
