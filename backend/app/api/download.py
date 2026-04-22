import uuid
from datetime import datetime, timezone
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import PlainTextResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.models.beat_sheet import BeatSheet
from app.models.chapter_version import ChapterVersion
from app.models.enums import TaskStatus
from app.models.task import Task
from app.models.task_analysis import TaskAnalysis
from app.models.user import User
from app.services.assembler import assemble_outline

router = APIRouter(prefix="/api/tasks", tags=["download"])

_DONE_STATUSES = {TaskStatus.DONE, TaskStatus.DONE_DEGRADED}


@router.get("/{task_id}/download", response_class=PlainTextResponse)
async def download_task(
    task_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PlainTextResponse:
    # Load task and verify ownership
    task_result = await db.execute(
        select(Task).where(Task.id == task_id, Task.user_id == current_user.id)
    )
    task = task_result.scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")

    if task.status not in _DONE_STATUSES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Task is not complete. Current status: {task.status}",
        )

    # Load TaskAnalysis
    analysis_result = await db.execute(
        select(TaskAnalysis).where(TaskAnalysis.task_id == task_id)
    )
    analysis = analysis_result.scalar_one_or_none()
    analysis_dict: dict = {}
    if analysis is not None:
        analysis_dict = {
            "style_analysis": analysis.style_analysis,
            "story_framework": analysis.story_framework,
            "char_network": analysis.char_network,
            "world_settings": analysis.world_settings,
            "main_plots": analysis.main_plots,
            "stage_division": analysis.stage_division,
        }

    # Load active ChapterVersions
    cv_result = await db.execute(
        select(ChapterVersion)
        .where(ChapterVersion.task_id == task_id, ChapterVersion.is_active == True)
        .order_by(ChapterVersion.chapter)
    )
    active_versions = cv_result.scalars().all()

    # Load BeatSheets for titles
    bs_result = await db.execute(
        select(BeatSheet)
        .where(BeatSheet.task_id == task_id)
        .order_by(BeatSheet.chapter)
    )
    beat_sheets = {bs.chapter: bs for bs in bs_result.scalars().all()}

    chapters = []
    for cv in active_versions:
        bs = beat_sheets.get(cv.chapter)
        chapters.append(
            {
                "chapter": cv.chapter,
                "title": bs.title if bs else "",
                "content": cv.content,
            }
        )

    task_info = {
        "file_name": task.file_name or "upload.txt",
        "word_count": task.word_count,
        "original_chapter_count": task.original_chapter_count,
    }

    outline_text = assemble_outline(task_info, analysis_dict, chapters)

    # Build filename: {original_name_without_txt}_60chapters_{YYYYMMDD}.txt
    # 创建日期 = 任务创建时间（task.created_at），不是下载时间。
    base_name = (task.file_name or "upload.txt").removesuffix(".txt")
    created = task.created_at or datetime.now(timezone.utc)
    date_str = created.strftime("%Y%m%d")
    download_filename = f"{base_name}_60chapters_{date_str}.txt"

    # RFC 5987: ASCII-safe `filename` for old clients + UTF-8 `filename*` for the
    # rest. Without filename*, Starlette would try to latin-1-encode any non-ASCII
    # bytes and raise UnicodeEncodeError before the response leaves the app.
    ascii_fallback = download_filename.encode("ascii", errors="replace").decode("ascii")
    quoted = quote(download_filename, safe="")

    return PlainTextResponse(
        content=outline_text,
        media_type="text/plain; charset=utf-8",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{ascii_fallback}"; filename*=UTF-8\'\'{quoted}'
            )
        },
    )
