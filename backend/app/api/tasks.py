import hashlib
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Form, HTTPException, Query, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.config import settings
from app.infra.redis_client import RedisClient
from app.models.audit_log import AuditLog
from app.models.beat_sheet import BeatSheet
from app.models.chapter_version import ChapterVersion
from app.models.global_constant import GlobalConstant
from app.models.enums import AuditActionType, NodeCardQuality, TaskStatus, Tier
from app.models.model_health import ModelHealth
from app.models.model_plan import ModelPlan
from app.models.node_card import NodeCard
from app.models.task import Task
from app.models.task_analysis import TaskAnalysis
from app.models.token_log import TokenLog
from app.models.user import User
from app.schemas.task import TaskListResponse, TaskResponse
from app.services.preprocessor import count_words, detect_and_decode, preprocess_text

router = APIRouter(prefix="/api/tasks", tags=["tasks"])

CHAPTER_PATTERN = re.compile(r"第[一二三四五六七八九十百千\d]+章")


@router.get("/available-plans")
async def list_available_model_plans(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """Return every model plan plus a per-plan ``health_ok`` flag derived
    from joining model_health.is_ok against each plan's six referenced
    SKUs (B/CD/E primary + fallback). The picker uses health_ok — not
    is_active — to decide which plans to gray out, so the operator sees
    "available" plans highlighted and only model-chain failures dimmed.

    health_ok values:
      * True   → every referenced SKU has a healthy probe row
      * False  → at least one SKU has an unhealthy probe row
      * None   → at least one SKU has never been probed (insufficient data)

    Separated from the admin /model-plans endpoint so non-admin users can
    still load the picker — that one requires admin role and would 403 a
    non-admin into an empty list."""
    plan_rows = await db.execute(
        select(ModelPlan).order_by(
            ModelPlan.is_active.desc(), ModelPlan.created_at
        )
    )
    plans = list(plan_rows.scalars().all())

    health_rows = await db.execute(select(ModelHealth))
    health_by_model: dict[str, bool] = {
        h.model_name: bool(h.is_ok) for h in health_rows.scalars().all()
    }

    out: list[dict] = []
    for p in plans:
        referenced = [
            p.stage_b_primary, p.stage_b_fallback,
            p.stage_cd_primary, p.stage_cd_fallback,
            p.stage_e_primary, p.stage_e_fallback,
        ]
        statuses = [health_by_model.get(m) for m in referenced if m]
        if not statuses:
            health_ok: bool | None = None
        elif None in statuses:
            health_ok = None
        else:
            health_ok = all(statuses)

        out.append({
            "id": str(p.id),
            "plan_name": p.plan_name,
            "stage_b_primary": p.stage_b_primary,
            "stage_b_fallback": p.stage_b_fallback,
            "stage_cd_primary": p.stage_cd_primary,
            "stage_cd_fallback": p.stage_cd_fallback,
            "stage_e_primary": p.stage_e_primary,
            "stage_e_fallback": p.stage_e_fallback,
            "is_active": p.is_active,
            "health_ok": health_ok,
            "created_at": p.created_at.isoformat() if p.created_at else None,
        })
    return out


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

    # output_word_count + chapters_completed: SUM(word_count) and COUNT(*)
    # over active chapter_versions per task. One pass, two aggregates.
    output_rows = await db.execute(
        select(
            ChapterVersion.task_id,
            func.coalesce(func.sum(ChapterVersion.word_count), 0),
            func.count(ChapterVersion.id),
        )
        .where(
            ChapterVersion.task_id.in_(task_ids),
            ChapterVersion.is_active == True,  # noqa: E712
        )
        .group_by(ChapterVersion.task_id)
    )
    output_by_task: dict[uuid.UUID, tuple[int, int]] = {
        row[0]: (int(row[1]), int(row[2])) for row in output_rows.all()
    }

    # model_plan_name lookup so the UI doesn't need a second admin-only
    # round-trip just to resolve a UUID.
    plan_ids = {t.model_plan_id for t in tasks if t.model_plan_id is not None}
    plan_name_by_id: dict[uuid.UUID, str] = {}
    if plan_ids:
        plan_rows = await db.execute(
            select(ModelPlan.id, ModelPlan.plan_name).where(ModelPlan.id.in_(plan_ids))
        )
        plan_name_by_id = {row[0]: row[1] for row in plan_rows.all()}

    # consistency_flags: count of beat sheets where Stage D's check_consistency
    # decided the previous chapter's output_state and the current chapter's
    # input_state share no Chinese-name overlap.
    consistency_rows = await db.execute(
        select(BeatSheet.task_id, func.count())
        .where(
            BeatSheet.task_id.in_(task_ids),
            BeatSheet.consistency_flag == True,  # noqa: E712
        )
        .group_by(BeatSheet.task_id)
    )
    consistency_by_task: dict[uuid.UUID, int] = {
        row[0]: int(row[1]) for row in consistency_rows.all()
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
        out_wc, ch_done = output_by_task.get(t.id, (0, 0))
        resp.output_word_count = out_wc if out_wc > 0 else None
        resp.chapters_completed = ch_done
        resp.model_plan_name = plan_name_by_id.get(t.model_plan_id)
        resp.consistency_flags = consistency_by_task.get(t.id, 0)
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


# Statuses where a retry should resume in place rather than restart from scratch.
_RESUMABLE_STATUSES = {
    TaskStatus.UPLOADED,
    TaskStatus.PROCESSING_B,
    TaskStatus.PROCESSING_C,
    TaskStatus.PROCESSING_D,
    TaskStatus.PROCESSING_E,
    TaskStatus.PROCESSING_F,
}
_RESTART_FROM_BEGINNING_STATUSES = {
    TaskStatus.FAILED,
    TaskStatus.OVERLIMIT,
    TaskStatus.QUALITY_ERROR,
}
# status → stage letter to re-publish on resume.
_STATUS_TO_STAGE = {
    TaskStatus.UPLOADED: "B",
    TaskStatus.PROCESSING_B: "B",
    TaskStatus.PROCESSING_C: "C",
    TaskStatus.PROCESSING_D: "D",
    TaskStatus.PROCESSING_E: "E",
    TaskStatus.PROCESSING_F: "F",
}


def decide_retry_action(status: TaskStatus) -> tuple[str, str] | None:
    """Pure routing helper for ``POST /tasks/{id}/retry``.

    Returns ``(mode, stage_to_publish)`` where:
      - ``mode`` is ``"restart"`` for failure statuses (caller wipes data and
        bumps ``run_no``) or ``"resume"`` for in-pipeline statuses.
      - ``stage_to_publish`` is the single-letter stage code to publish on the
        Redis stream so the worker resumes work.

    Returns ``None`` if the task is already complete and must not be retried.
    """
    if status in _RESTART_FROM_BEGINNING_STATUSES:
        return "restart", "B"
    if status in _RESUMABLE_STATUSES:
        return "resume", _STATUS_TO_STAGE[status]
    return None


class RetryTaskResponse(BaseModel):
    task_id: uuid.UUID
    run_no: int
    status: TaskStatus
    mode: str  # "restart" | "resume"
    published_stage: str


@router.post("/{task_id}/retry", response_model=RetryTaskResponse)
async def retry_task(
    task_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> RetryTaskResponse:
    """Owner-side retry / resume.

    - Failed tasks (FAILED / OVERLIMIT / QUALITY_ERROR) → full restart from
      stage B: increment ``run_no``, wipe generated artefacts, audit log.
    - Stuck-in-pipeline tasks (UPLOADED / PROCESSING_*) → resume in place by
      republishing the current stage to Redis. No data is deleted; ``run_no``
      is preserved. Stage workers are idempotent within a stage (Stage E uses
      ``e_group_done`` as a checkpoint).
    - Completed tasks (DONE / DONE_DEGRADED) → 400.
    """
    result = await db.execute(
        select(Task).where(Task.id == task_id, Task.user_id == current_user.id)
    )
    task = result.scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")

    # task.status is declared as TaskStatus but the column is String(30), so
    # SQLAlchemy returns a plain str. Coerce so `.value` and friends are safe.
    original_status = (
        task.status if isinstance(task.status, TaskStatus) else TaskStatus(task.status)
    )
    decision = decide_retry_action(original_status)
    if decision is None:
        # DONE / DONE_DEGRADED — already complete, nothing to retry.
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Task already complete (status={original_status.value}); cannot retry.",
        )
    mode, publish_stage = decision

    # Any manual retry resets the auto-retry bookkeeping — the user has
    # taken ownership of the failure, so the sweeper must not double-up.
    task.auto_retry_count = 0
    task.next_auto_retry_at = None
    task.failed_at_stage = None
    task.failure_reason = None

    if mode == "restart":
        task.run_no += 1
        task.status = TaskStatus.UPLOADED
        task.completed_at = None
        task.e_group_done = 0

        await db.execute(delete(ChapterVersion).where(ChapterVersion.task_id == task_id))
        await db.execute(delete(BeatSheet).where(BeatSheet.task_id == task_id))
        # GlobalConstant has UNIQUE(task_id); a leftover row from a prior
        # partial Stage C run would crash the next run with a constraint
        # violation, so wipe it alongside the others on full restart.
        await db.execute(delete(GlobalConstant).where(GlobalConstant.task_id == task_id))
        await db.execute(delete(TaskAnalysis).where(TaskAnalysis.task_id == task_id))
        await db.execute(delete(NodeCard).where(NodeCard.task_id == task_id))

        db.add(
            AuditLog(
                task_id=task_id,
                chapter=None,
                action_type=AuditActionType.MANUAL_RESTART,
                operator_id=current_user.id,
                from_version=None,
                to_version=None,
                remark=(
                    f"Owner restart from {original_status.value}, "
                    f"new run_no={task.run_no}"
                ),
            )
        )
    else:  # resume
        db.add(
            AuditLog(
                task_id=task_id,
                chapter=None,
                action_type=AuditActionType.MANUAL_RESTART,
                operator_id=current_user.id,
                from_version=None,
                to_version=None,
                remark=(
                    f"Owner resume at stage {publish_stage} "
                    f"(status={original_status.value}, run_no={task.run_no})"
                ),
            )
        )

    await db.commit()

    redis_client = RedisClient(settings.redis_url)
    await redis_client.connect()
    try:
        await redis_client.publish_stage(settings.stream_name, str(task_id), publish_stage)
    finally:
        await redis_client.close()

    return RetryTaskResponse(
        task_id=task_id,
        run_no=task.run_no,
        status=task.status,
        mode=mode,
        published_stage=publish_stage,
    )
