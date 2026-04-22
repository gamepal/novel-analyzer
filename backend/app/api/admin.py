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
from app.models.model_plan import ModelPlan
from app.models.node_card import NodeCard
from app.models.task import Task
from app.models.task_analysis import TaskAnalysis
from app.models.user import User
from app.schemas.admin import (
    CreateUserRequest,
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
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> list[ModelPlanResponse]:
    result = await db.execute(select(ModelPlan).order_by(ModelPlan.created_at))
    plans = result.scalars().all()
    return [ModelPlanResponse.model_validate(p) for p in plans]


@router.post("/model-plans", response_model=ModelPlanResponse, status_code=status.HTTP_201_CREATED)
async def create_model_plan(
    body: ModelPlanRequest,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
) -> ModelPlanResponse:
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

    # Delete all generated data for this task
    await db.execute(delete(ChapterVersion).where(ChapterVersion.task_id == task_id))
    await db.execute(delete(BeatSheet).where(BeatSheet.task_id == task_id))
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
