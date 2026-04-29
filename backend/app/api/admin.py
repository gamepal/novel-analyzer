import logging
import os
import uuid

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_admin
from app.auth import hash_password
from app.config import settings
from app.infra.redis_client import RedisClient
from app.models.audit_log import AuditLog
from app.models.beat_sheet import BeatSheet
from app.models.chapter_version import ChapterVersion
from app.models.enums import AuditActionType, TaskStatus, UserRole
from app.models.api_credential import ApiCredential
from app.models.global_constant import GlobalConstant
from app.models.model_health import ModelHealth
from app.models.model_plan import ModelPlan
from app.models.node_card import NodeCard
from app.models.task import Task
from app.models.task_analysis import TaskAnalysis
from app.models.token_log import TokenLog
from app.models.user import User

logger = logging.getLogger(__name__)
from app.schemas.admin import (
    ApiKeyResponse,
    ApiKeyUpdateRequest,
    CreateUserRequest,
    ModelHealthResponse,
    ModelPlanRequest,
    ModelPlanResponse,
    UserResponse,
)

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/users", response_model=list[UserResponse])
async def list_users(
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[UserResponse]:
    result = await db.execute(select(User).order_by(User.created_at))
    users = result.scalars().all()
    return [UserResponse.model_validate(u) for u in users]


@router.post("/users", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    body: CreateUserRequest,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> UserResponse:
    # Check duplicate email
    existing = await db.execute(select(User).where(User.email == body.email))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered",
        )

    try:
        role = UserRole(body.role)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid role '{body.role}'. Must be one of: {[r.value for r in UserRole]}",
        )

    user = User(
        email=body.email,
        password_hash=hash_password(body.password),
        role=role,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return UserResponse.model_validate(user)


@router.get("/model-plans", response_model=list[ModelPlanResponse])
async def list_model_plans(
    active_only: bool = False,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[ModelPlanResponse]:
    """List model plans. Pass ``active_only=true`` to hide deactivated plans
    (e.g., for the task-creation picker, which should never show plans an
    operator has deliberately retired). Admin management views call without
    the flag to see the full inventory including is_active=false rows."""
    stmt = select(ModelPlan).order_by(ModelPlan.created_at)
    if active_only:
        stmt = stmt.where(ModelPlan.is_active == True)  # noqa: E712
    result = await db.execute(stmt)
    plans = result.scalars().all()
    return [ModelPlanResponse.model_validate(p) for p in plans]


def _validate_model_plan_fields(body: ModelPlanRequest) -> None:
    """Ensure every referenced model maps to a known provider.

    Rejects plans that reference an unknown provider prefix at save time —
    catching typos / legacy ids before the task actually tries to call
    the model mid-pipeline. We only check the prefix (cheap, deterministic);
    live reachability is tracked separately by the model_health sweeper
    so admins still see a red dot for models that parse fine but aren't
    published yet (e.g. a future DeepSeek SKU).
    """
    from app.llm.adapter import _detect_provider

    all_primaries_empty = not any([
        (body.stage_b_primary or "").strip(),
        (body.stage_cd_primary or "").strip(),
        (body.stage_e_primary or "").strip(),
    ])
    if all_primaries_empty:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="至少要填写一个阶段的主模型",
        )

    fields = {
        "stage_b_primary": body.stage_b_primary,
        "stage_b_fallback": body.stage_b_fallback,
        "stage_cd_primary": body.stage_cd_primary,
        "stage_cd_fallback": body.stage_cd_fallback,
        "stage_e_primary": body.stage_e_primary,
        "stage_e_fallback": body.stage_e_fallback,
    }
    unknown: list[str] = []
    for field_name, model_name in fields.items():
        name = (model_name or "").strip()
        if not name:
            continue
        try:
            _detect_provider(name)
        except ValueError:
            unknown.append(f"{field_name}={name}")
    if unknown:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "无法识别以下模型名的厂商前缀（应以 claude / gemini / moonshot / deepseek 开头）："
                + "; ".join(unknown)
            ),
        )


@router.post("/model-plans", response_model=ModelPlanResponse, status_code=status.HTTP_201_CREATED)
async def create_model_plan(
    body: ModelPlanRequest,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> ModelPlanResponse:
    _validate_model_plan_fields(body)
    plan = ModelPlan(
        plan_name=body.plan_name,
        stage_b_primary=body.stage_b_primary or "",
        stage_b_fallback=body.stage_b_fallback or "",
        stage_cd_primary=body.stage_cd_primary or "",
        stage_cd_fallback=body.stage_cd_fallback or "",
        stage_e_primary=body.stage_e_primary or "",
        stage_e_fallback=body.stage_e_fallback or "",
    )
    db.add(plan)
    await db.commit()
    await db.refresh(plan)
    return ModelPlanResponse.model_validate(plan)


@router.put("/model-plans/{plan_id}", response_model=ModelPlanResponse)
async def update_model_plan(
    plan_id: uuid.UUID,
    body: ModelPlanRequest,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> ModelPlanResponse:
    _validate_model_plan_fields(body)
    plan = await db.get(ModelPlan, plan_id)
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="模型方案不存在")

    plan.plan_name = body.plan_name
    plan.stage_b_primary = body.stage_b_primary or ""
    plan.stage_b_fallback = body.stage_b_fallback or ""
    plan.stage_cd_primary = body.stage_cd_primary or ""
    plan.stage_cd_fallback = body.stage_cd_fallback or ""
    plan.stage_e_primary = body.stage_e_primary or ""
    plan.stage_e_fallback = body.stage_e_fallback or ""
    plan.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(plan)
    return ModelPlanResponse.model_validate(plan)


@router.delete("/model-plans/{plan_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_model_plan(
    plan_id: uuid.UUID,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> None:
    plan = await db.get(ModelPlan, plan_id)
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="模型方案不存在")

    ref_count_result = await db.execute(
        select(func.count()).select_from(Task).where(Task.model_plan_id == plan_id)
    )
    ref_count = ref_count_result.scalar_one()
    if ref_count > 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"该方案被 {ref_count} 个任务引用，无法删除",
        )

    await db.delete(plan)
    await db.commit()


@router.post("/tasks/{task_id}/restart")
async def restart_task(
    task_id: uuid.UUID,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> dict:
    # Load task
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")

    # PRD 12.4: increment run_no, reset status, clear completed_at, e_group_done=0
    task.run_no += 1
    task.status = TaskStatus.UPLOADED
    task.completed_at = None
    task.e_group_done = 0

    # Delete all generated data for this task. GlobalConstant must be
    # wiped alongside the others — its UNIQUE(task_id) constraint means a
    # leftover row from a prior partial Stage C will crash the next run.
    await db.execute(delete(ChapterVersion).where(ChapterVersion.task_id == task_id))
    await db.execute(delete(BeatSheet).where(BeatSheet.task_id == task_id))
    await db.execute(delete(GlobalConstant).where(GlobalConstant.task_id == task_id))
    await db.execute(delete(TaskAnalysis).where(TaskAnalysis.task_id == task_id))
    await db.execute(delete(NodeCard).where(NodeCard.task_id == task_id))

    # Write audit log
    audit = AuditLog(
        task_id=task_id,
        chapter=None,
        action_type=AuditActionType.MANUAL_RESTART,
        operator_id=admin.id,
        from_version=None,
        to_version=None,
        remark=f"Manual restart by admin, new run_no={task.run_no}",
    )
    db.add(audit)
    await db.commit()

    # Re-publish to Redis stream stage "B"
    redis_client = RedisClient(settings.redis_url)
    await redis_client.connect()
    try:
        await redis_client.publish_stage(settings.stream_name, str(task_id), "B")
    finally:
        await redis_client.close()

    return {"task_id": str(task_id), "run_no": task.run_no, "status": task.status}


@router.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_task(
    task_id: uuid.UUID,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Admin-only hard delete of a task and all its artefacts.

    Wipes child rows (chapters, beat sheets, node cards, token logs, audit
    logs, global constants, task analyses) and the uploaded source file.
    The shared ``slice_units`` table is keyed by ``file_hash``, not task id,
    and is left alone so other tasks sharing the same source are unaffected.
    """
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")

    # Order matters only loosely — every child row has task_id FK, no
    # cross-child FK besides node_cards → slice_units which we preserve.
    await db.execute(delete(ChapterVersion).where(ChapterVersion.task_id == task_id))
    await db.execute(delete(BeatSheet).where(BeatSheet.task_id == task_id))
    await db.execute(delete(TaskAnalysis).where(TaskAnalysis.task_id == task_id))
    await db.execute(delete(NodeCard).where(NodeCard.task_id == task_id))
    await db.execute(delete(GlobalConstant).where(GlobalConstant.task_id == task_id))
    await db.execute(delete(TokenLog).where(TokenLog.task_id == task_id))
    await db.execute(delete(AuditLog).where(AuditLog.task_id == task_id))
    await db.delete(task)
    await db.commit()

    # Best-effort cleanup of the on-disk preprocessed upload. The DB row is
    # already gone so a filesystem hiccup here must not roll anything back.
    upload_path = os.path.join(settings.upload_dir, f"{task_id}.txt")
    try:
        if os.path.exists(upload_path):
            os.remove(upload_path)
    except OSError:
        logger.warning("delete_task: failed to remove %s", upload_path, exc_info=True)


# ---------------------------------------------------------------------------
# Third-party API-key management
# ---------------------------------------------------------------------------

_PROVIDERS: tuple[str, ...] = ("anthropic", "gemini", "moonshot", "deepseek")


def _env_api_key(provider: str) -> str | None:
    if provider == "anthropic":
        return settings.anthropic_api_key or None
    if provider == "gemini":
        return settings.gemini_api_key or None
    if provider == "moonshot":
        return settings.moonshot_api_key or None
    if provider == "deepseek":
        return settings.deepseek_api_key or None
    return None


def _mask_key(raw: str | None) -> str:
    if not raw:
        return "—"
    tail = raw[-4:] if len(raw) >= 4 else raw
    return "•" * max(4, len(raw) - 4) + tail


@router.get("/api-keys", response_model=list[ApiKeyResponse])
async def list_api_keys(
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[ApiKeyResponse]:
    """Report each provider's key status.

    For safety the raw key is never returned, even to admins — only a masked
    preview that surfaces the last 4 characters so operators can tell which
    key is active.
    """
    rows = await db.execute(select(ApiCredential))
    overrides = {row.provider: row for row in rows.scalars().all()}
    out: list[ApiKeyResponse] = []
    for provider in _PROVIDERS:
        db_row = overrides.get(provider)
        env_val = _env_api_key(provider)
        if db_row and db_row.api_key:
            out.append(ApiKeyResponse(
                provider=provider,
                has_override=True,
                masked_key=_mask_key(db_row.api_key),
                effective_source="db",
                updated_at=db_row.updated_at,
            ))
        elif env_val:
            out.append(ApiKeyResponse(
                provider=provider,
                has_override=False,
                masked_key=_mask_key(env_val),
                effective_source="env",
                updated_at=None,
            ))
        else:
            out.append(ApiKeyResponse(
                provider=provider,
                has_override=False,
                masked_key="—",
                effective_source="none",
                updated_at=None,
            ))
    return out


@router.put("/api-keys/{provider}", response_model=ApiKeyResponse)
async def update_api_key(
    provider: str,
    body: ApiKeyUpdateRequest,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> ApiKeyResponse:
    if provider not in _PROVIDERS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown provider: {provider}",
        )
    new_key = (body.api_key or "").strip()
    if not new_key:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="api_key cannot be empty — use DELETE to revert to env",
        )
    row = await db.get(ApiCredential, provider)
    now = datetime.utcnow()
    if row is None:
        row = ApiCredential(provider=provider, api_key=new_key, updated_at=now)
        db.add(row)
    else:
        row.api_key = new_key
        row.updated_at = now
    await db.commit()
    await db.refresh(row)
    return ApiKeyResponse(
        provider=provider,
        has_override=True,
        masked_key=_mask_key(row.api_key),
        effective_source="db",
        updated_at=row.updated_at,
    )


@router.delete("/api-keys/{provider}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_api_key(
    provider: str,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Drop the DB override so the provider falls back to the env var."""
    if provider not in _PROVIDERS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown provider: {provider}",
        )
    row = await db.get(ApiCredential, provider)
    if row is not None:
        await db.delete(row)
        await db.commit()


# ---------------------------------------------------------------------------
# Model health
# ---------------------------------------------------------------------------


@router.get("/model-health", response_model=list[ModelHealthResponse])
async def list_model_health(
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[ModelHealthResponse]:
    """Return the latest probe result for every model referenced by a plan."""
    rows = await db.execute(
        select(ModelHealth).order_by(ModelHealth.model_name)
    )
    return [ModelHealthResponse.model_validate(r) for r in rows.scalars().all()]


@router.post("/model-health/check")
async def trigger_model_health_check(
    admin: User = Depends(require_admin),
) -> dict:
    """Ad-hoc probe trigger so admins don't have to wait for the next sweep.

    The actual probe runs in the background and updates ``model_health``;
    the client should re-GET ``/model-health`` after a few seconds.
    """
    from app.worker.model_health import _sweep_once

    async def _run() -> None:
        try:
            await _sweep_once()
        except Exception:
            logger.exception("ad-hoc model_health sweep failed")

    # Fire-and-forget; don't block the HTTP response on provider latency.
    import asyncio as _asyncio

    _asyncio.create_task(_run())
    return {"triggered": True}
