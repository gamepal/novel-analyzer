import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.models.audit_log import AuditLog
from app.models.beat_sheet import BeatSheet
from app.models.chapter_version import ChapterVersion
from app.models.enums import AuditActionType
from app.models.task import Task
from app.models.user import User
from app.schemas.chapter import ChapterSummary, ChapterVersionResponse
from app.services.chapter_regen import RegenerationError, regenerate_chapter

router = APIRouter(prefix="/api/tasks", tags=["chapters"])


async def _get_task_for_user(
    task_id: uuid.UUID, current_user: User, db: AsyncSession
) -> Task:
    result = await db.execute(
        select(Task).where(Task.id == task_id, Task.user_id == current_user.id)
    )
    task = result.scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")
    return task


@router.get("/{task_id}/chapters", response_model=list[ChapterSummary])
async def list_chapters(
    task_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ChapterSummary]:
    await _get_task_for_user(task_id, current_user, db)

    # Load active chapter versions
    cv_result = await db.execute(
        select(ChapterVersion)
        .where(ChapterVersion.task_id == task_id, ChapterVersion.is_active == True)
        .order_by(ChapterVersion.chapter)
    )
    active_versions = cv_result.scalars().all()

    # Load beat sheets for titles
    bs_result = await db.execute(
        select(BeatSheet)
        .where(BeatSheet.task_id == task_id)
        .order_by(BeatSheet.chapter)
    )
    beat_sheets = {bs.chapter: bs for bs in bs_result.scalars().all()}

    summaries = []
    for cv in active_versions:
        bs = beat_sheets.get(cv.chapter)
        title = bs.title if bs else None
        summaries.append(
            ChapterSummary(
                chapter=cv.chapter,
                title=title,
                word_count=cv.word_count,
                status=cv.status,
                flag_reason=cv.flag_reason or [],
                is_active=cv.is_active,
                version=cv.version,
            )
        )

    return summaries


@router.get("/{task_id}/chapters/{chapter}/versions", response_model=list[ChapterVersionResponse])
async def list_chapter_versions(
    task_id: uuid.UUID,
    chapter: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[ChapterVersionResponse]:
    await _get_task_for_user(task_id, current_user, db)

    result = await db.execute(
        select(ChapterVersion)
        .where(ChapterVersion.task_id == task_id, ChapterVersion.chapter == chapter)
        .order_by(ChapterVersion.version)
    )
    versions = result.scalars().all()

    if not versions:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chapter not found")

    return [ChapterVersionResponse.model_validate(v) for v in versions]


async def _set_active_version(
    task_id: uuid.UUID,
    chapter: int,
    target_version: int,
    action_type: AuditActionType,
    current_user: User,
    db: AsyncSession,
) -> ChapterVersionResponse:
    # Get current active version for audit log
    active_result = await db.execute(
        select(ChapterVersion).where(
            ChapterVersion.task_id == task_id,
            ChapterVersion.chapter == chapter,
            ChapterVersion.is_active == True,
        )
    )
    current_active = active_result.scalar_one_or_none()
    from_version = current_active.version if current_active else None

    # Verify target version exists
    target_result = await db.execute(
        select(ChapterVersion).where(
            ChapterVersion.task_id == task_id,
            ChapterVersion.chapter == chapter,
            ChapterVersion.version == target_version,
        )
    )
    target = target_result.scalar_one_or_none()
    if target is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Version {target_version} not found for chapter {chapter}",
        )

    # Transaction: set all to False, then target to True
    await db.execute(
        update(ChapterVersion)
        .where(ChapterVersion.task_id == task_id, ChapterVersion.chapter == chapter)
        .values(is_active=False)
    )
    await db.execute(
        update(ChapterVersion)
        .where(
            ChapterVersion.task_id == task_id,
            ChapterVersion.chapter == chapter,
            ChapterVersion.version == target_version,
        )
        .values(is_active=True)
    )

    # Write AuditLog
    audit = AuditLog(
        task_id=task_id,
        chapter=chapter,
        action_type=action_type,
        operator_id=current_user.id,
        from_version=from_version,
        to_version=target_version,
    )
    db.add(audit)
    await db.commit()

    # Re-fetch target to return updated state
    await db.refresh(target)
    return ChapterVersionResponse.model_validate(target)


@router.post("/{task_id}/chapters/{chapter}/adopt", response_model=ChapterVersionResponse)
async def adopt_version(
    task_id: uuid.UUID,
    chapter: int,
    version: int = Query(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ChapterVersionResponse:
    await _get_task_for_user(task_id, current_user, db)
    return await _set_active_version(
        task_id, chapter, version, AuditActionType.ADOPT, current_user, db
    )


@router.post("/{task_id}/chapters/{chapter}/rollback", response_model=ChapterVersionResponse)
async def rollback_version(
    task_id: uuid.UUID,
    chapter: int,
    version: int = Query(...),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ChapterVersionResponse:
    await _get_task_for_user(task_id, current_user, db)
    return await _set_active_version(
        task_id, chapter, version, AuditActionType.ROLLBACK, current_user, db
    )


class RegenerateRequest(BaseModel):
    prompt: str = ""
    intensity: int = 30


@router.post(
    "/{task_id}/chapters/{chapter}/regenerate",
    response_model=ChapterVersionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def regenerate(
    task_id: uuid.UUID,
    chapter: int,
    body: RegenerateRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ChapterVersionResponse:
    task = await _get_task_for_user(task_id, current_user, db)
    try:
        new_version = await regenerate_chapter(
            db=db,
            task=task,
            chapter=chapter,
            user_prompt=body.prompt,
            operator_id=current_user.id,
            intensity=body.intensity,
        )
    except RegenerationError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    return ChapterVersionResponse.model_validate(new_version)
