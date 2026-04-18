import hashlib
import os
import re
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.config import settings
from app.infra.redis_client import RedisClient
from app.models.enums import TaskStatus, Tier
from app.models.task import Task
from app.models.user import User
from app.schemas.task import TaskListResponse, TaskResponse

router = APIRouter(prefix="/api/tasks", tags=["tasks"])

CHAPTER_PATTERN = re.compile(r"第[一二三四五六七八九十百千\d]+章")


def _detect_encoding(data: bytes) -> str:
    """Try UTF-8 first, then fall back to chardet."""
    try:
        data.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        try:
            import chardet

            detected = chardet.detect(data)
            return detected.get("encoding") or "utf-8"
        except ImportError:
            return "utf-8"


def _count_words(text: str) -> int:
    """Count Chinese characters + space-separated tokens."""
    chinese_chars = len(re.findall(r"[\u4e00-\u9fff]", text))
    other_words = len(re.findall(r"[a-zA-Z0-9]+", text))
    return chinese_chars + other_words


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

    # Detect encoding and decode
    encoding = _detect_encoding(data)
    try:
        text = data.decode(encoding)
    except (UnicodeDecodeError, LookupError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot decode file. Please upload a valid UTF-8 text file.",
        )

    # Count words
    word_count = _count_words(text)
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

    # Save file
    task_id = uuid.uuid4()
    os.makedirs(settings.upload_dir, exist_ok=True)
    file_path = os.path.join(settings.upload_dir, f"{task_id}.txt")
    with open(file_path, "wb") as f:
        f.write(data)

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

    return TaskListResponse(
        tasks=[TaskResponse.model_validate(t) for t in tasks],
        total=total,
        page=page,
        page_size=page_size,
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
    return TaskResponse.model_validate(task)
