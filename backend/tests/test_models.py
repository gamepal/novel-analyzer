import uuid

import pytest

from app.models.enums import NodeCardQuality, TaskStatus, Tier, UserRole
from app.models.chapter_version import ChapterVersion
from app.models.model_plan import ModelPlan
from app.models.slice_unit import SliceUnit
from app.models.task import Task
from app.models.user import User


# ---------------------------------------------------------------------------
# Enum value tests
# ---------------------------------------------------------------------------

def test_task_status_values():
    assert TaskStatus.UPLOADED == "UPLOADED"
    assert TaskStatus.PROCESSING_B == "PROCESSING_B"
    assert TaskStatus.DONE == "DONE"
    assert TaskStatus.FAILED == "FAILED"
    assert TaskStatus.OVERLIMIT == "OVERLIMIT"
    assert TaskStatus.QUALITY_ERROR == "QUALITY_ERROR"


def test_tier_values():
    assert Tier.SHORT == "short"
    assert Tier.STANDARD == "standard"


def test_user_role_values():
    assert UserRole.ADMIN == "admin"
    assert UserRole.USER == "user"


# ---------------------------------------------------------------------------
# ORM tests (async, use db_session fixture from conftest)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_create_user(db_session):
    user = User(
        email="test@example.com",
        password_hash="hashed_password",
        role=UserRole.USER,
    )
    db_session.add(user)
    await db_session.commit()

    assert user.id is not None
    assert isinstance(user.id, uuid.UUID)
    assert user.email == "test@example.com"
    assert user.role == UserRole.USER


@pytest.mark.asyncio
async def test_create_task_with_fks(db_session):
    user = User(
        email="taskowner@example.com",
        password_hash="pw_hash",
        role=UserRole.USER,
    )
    db_session.add(user)
    await db_session.flush()

    plan = ModelPlan(
        plan_name="default",
        stage_b_primary="claude-3-5-sonnet",
        stage_b_fallback="gemini-1.5-pro",
        stage_cd_primary="claude-3-5-sonnet",
        stage_cd_fallback="gemini-1.5-pro",
        stage_e_primary="claude-3-5-sonnet",
        stage_e_fallback="gemini-1.5-pro",
    )
    db_session.add(plan)
    await db_session.flush()

    task = Task(
        file_hash="abc123" * 10,
        file_name="novel.txt",
        word_count=50000,
        original_chapter_count=100,
        tier=Tier.STANDARD,
        user_id=user.id,
        model_plan_id=plan.id,
    )
    db_session.add(task)
    await db_session.commit()

    assert task.id is not None
    assert task.status == TaskStatus.UPLOADED
    assert task.run_no == 1
    assert task.e_group_done == 0
    assert task.user_id == user.id
    assert task.model_plan_id == plan.id


@pytest.mark.asyncio
async def test_create_slice_unit_with_string_id(db_session):
    file_hash = "deadbeef" * 8
    slice_id = f"{file_hash[:8]}-0-1000"

    su = SliceUnit(
        id=slice_id,
        file_hash=file_hash,
        start_pos=0,
        end_pos=1000,
        raw_text="Some raw text content here.",
    )
    db_session.add(su)
    await db_session.commit()

    assert su.id == slice_id
    assert isinstance(su.id, str)


@pytest.mark.asyncio
async def test_create_chapter_version_explicit_is_active(db_session):
    user = User(
        email="cv_owner@example.com",
        password_hash="pw_hash",
        role=UserRole.USER,
    )
    db_session.add(user)
    await db_session.flush()

    plan = ModelPlan(
        plan_name="plan_cv",
        stage_b_primary="model-a",
        stage_b_fallback="model-b",
        stage_cd_primary="model-a",
        stage_cd_fallback="model-b",
        stage_e_primary="model-a",
        stage_e_fallback="model-b",
    )
    db_session.add(plan)
    await db_session.flush()

    task = Task(
        file_hash="feedface" * 8,
        file_name="book.txt",
        word_count=30000,
        original_chapter_count=60,
        tier=Tier.SHORT,
        user_id=user.id,
        model_plan_id=plan.id,
    )
    db_session.add(task)
    await db_session.flush()

    cv = ChapterVersion(
        task_id=task.id,
        chapter=1,
        version=1,
        content="Chapter one content goes here.",
        word_count=5,
        created_by="auto",
        is_active=True,
    )
    db_session.add(cv)
    await db_session.commit()

    assert cv.id is not None
    assert cv.is_active is True
    assert cv.status == "pending"
    assert cv.flag_reason == []
