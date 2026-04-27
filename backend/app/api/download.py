import io
import uuid
import zipfile
from datetime import datetime, timezone
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.models.beat_sheet import BeatSheet
from app.models.chapter_version import ChapterVersion
from app.models.enums import TaskStatus
from app.models.model_plan import ModelPlan
from app.models.task import Task
from app.models.task_analysis import TaskAnalysis
from app.models.user import User
from app.services.assembler import assemble_outline

router = APIRouter(prefix="/api/tasks", tags=["download"])

_DONE_STATUSES = {TaskStatus.DONE, TaskStatus.DONE_DEGRADED}
MAX_BULK_TASKS = 50


def _content_disposition(filename: str) -> str:
    ascii_fallback = filename.encode("ascii", errors="replace").decode("ascii")
    quoted = quote(filename, safe="")
    return f'attachment; filename="{ascii_fallback}"; filename*=UTF-8\'\'{quoted}'


async def _build_outline_for_task(task: Task, db: AsyncSession) -> tuple[str, str]:
    """Return (download_filename, outline_text) for a completed task."""
    analysis_result = await db.execute(
        select(TaskAnalysis).where(TaskAnalysis.task_id == task.id)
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

    cv_result = await db.execute(
        select(ChapterVersion)
        .where(ChapterVersion.task_id == task.id, ChapterVersion.is_active == True)  # noqa: E712
        .order_by(ChapterVersion.chapter)
    )
    active_versions = cv_result.scalars().all()

    bs_result = await db.execute(
        select(BeatSheet)
        .where(BeatSheet.task_id == task.id)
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

    base_name = (task.file_name or "upload.txt").removesuffix(".txt")
    created = task.created_at or datetime.now(timezone.utc)
    date_str = created.strftime("%Y%m%d")

    # Resolve the model plan name used for this run. Missing plan → leave
    # the slot out rather than emit "_None_" in the filename.
    plan_name = ""
    if task.model_plan_id is not None:
        plan_row = await db.execute(
            select(ModelPlan.plan_name).where(ModelPlan.id == task.model_plan_id)
        )
        plan_name = plan_row.scalar_one_or_none() or ""

    # Replace filesystem-hostile characters so Windows/macOS accept the file.
    safe_plan = "".join(
        ch if ch not in '<>:"/\\|?*' and ord(ch) >= 0x20 else "_"
        for ch in plan_name
    ).strip()

    parts = [base_name, "60章"]
    if safe_plan:
        parts.append(safe_plan)
    parts.append(date_str)
    download_filename = "_".join(parts) + ".txt"
    return download_filename, outline_text


@router.get("/{task_id}/download", response_class=PlainTextResponse)
async def download_task(
    task_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> PlainTextResponse:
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

    download_filename, outline_text = await _build_outline_for_task(task, db)

    return PlainTextResponse(
        content=outline_text,
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": _content_disposition(download_filename)},
    )


class BulkDownloadRequest(BaseModel):
    task_ids: list[uuid.UUID] = Field(..., min_length=1, max_length=MAX_BULK_TASKS)


@router.post("/bulk-download")
async def bulk_download_tasks(
    payload: BulkDownloadRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    """Package multiple completed tasks' outlines into a single ZIP.

    Only the caller's own completed tasks are included. Unknown / not-owned /
    not-yet-finished IDs are skipped silently. If the resulting set is empty,
    returns 400.
    """
    unique_ids = list({tid for tid in payload.task_ids})

    rows = await db.execute(
        select(Task).where(
            Task.id.in_(unique_ids),
            Task.user_id == current_user.id,
            Task.status.in_(_DONE_STATUSES),
        )
    )
    tasks = list(rows.scalars().all())

    if not tasks:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No downloadable tasks in the provided list.",
        )

    buf = io.BytesIO()
    used_names: dict[str, int] = {}
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for task in tasks:
            filename, outline = await _build_outline_for_task(task, db)
            # Avoid in-zip name collision when two source files share a base name.
            count = used_names.get(filename, 0)
            used_names[filename] = count + 1
            if count > 0:
                stem, _, ext = filename.rpartition(".")
                filename = f"{stem}_{count}.{ext}" if stem else f"{filename}_{count}"
            info = zipfile.ZipInfo(filename=filename)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.flag_bits |= 0x800  # UTF-8 filename flag for cross-platform clients
            zf.writestr(info, outline.encode("utf-8"))

    zip_name = f"novel-analyzer_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.zip"
    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": _content_disposition(zip_name)},
    )
