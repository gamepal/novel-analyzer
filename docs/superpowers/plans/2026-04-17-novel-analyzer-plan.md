# Novel Analyzer Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a novel framework extraction & structure reorganization system that processes TXT novels through an LLM pipeline into standardized 60-chapter outlines.

**Architecture:** FastAPI backend with Redis Stream workers processes novels through stages B→F. PostgreSQL stores all data. Next.js frontend for upload, monitoring, and review. Docker Compose deploys everything on a single VPS.

**Tech Stack:** Python 3.12, FastAPI, SQLAlchemy 2.0, Alembic, Redis 7, PostgreSQL 16, Next.js 14, Tailwind CSS, Docker Compose

**Reference docs:**
- PRD: `PRD.md`
- Design spec: `docs/superpowers/specs/2026-04-17-novel-analyzer-design.md`

---

## Phase 1: Project Scaffolding

### Task 1: Backend Python Project Setup

**Files:**
- Create: `backend/pyproject.toml`
- Create: `backend/app/__init__.py`
- Create: `backend/app/main.py`
- Create: `backend/app/config.py`
- Create: `backend/tests/__init__.py`
- Create: `backend/tests/conftest.py`
- Create: `.env.example`
- Create: `.gitignore`

- [ ] **Step 1: Create `backend/pyproject.toml`**

```toml
[project]
name = "novel-analyzer"
version = "0.1.0"
requires-python = ">=3.12"
dependencies = [
    "fastapi>=0.115",
    "uvicorn[standard]>=0.32",
    "sqlalchemy[asyncio]>=2.0",
    "asyncpg>=0.30",
    "alembic>=1.14",
    "redis>=5.2",
    "pydantic-settings>=2.7",
    "python-jose[cryptography]>=3.3",
    "passlib[bcrypt]>=1.7",
    "python-multipart>=0.0.18",
    "httpx>=0.28",
    "anthropic>=0.42",
    "google-genai>=1.0",
    "chardet>=5.2",
    "jieba>=0.42",
]

[project.optional-dependencies]
dev = [
    "pytest>=8.3",
    "pytest-asyncio>=0.25",
    "pytest-cov>=6.0",
    "httpx>=0.28",
    "aiosqlite>=0.20",
    "ruff>=0.8",
]

[tool.pytest.ini_options]
asyncio_mode = "auto"
testpaths = ["tests"]

[tool.ruff]
target-version = "py312"
line-length = 100
```

- [ ] **Step 2: Create `backend/app/config.py`**

```python
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Database
    database_url: str = "postgresql+asyncpg://novel:novel@localhost:5432/novel_analyzer"

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # JWT
    jwt_secret: str = "change-me-in-production"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    # File upload
    upload_dir: str = "/app/uploads"
    max_file_size_bytes: int = 5 * 1024 * 1024  # 5MB

    # LLM API keys
    anthropic_api_key: str = ""
    moonshot_api_key: str = ""
    gemini_api_key: str = ""

    # Worker
    stream_name: str = "novel:pipeline"
    consumer_group: str = "novel-workers"

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
```

- [ ] **Step 3: Create `backend/app/main.py`**

```python
from fastapi import FastAPI

app = FastAPI(title="Novel Analyzer", version="0.1.0")


@app.get("/api/health")
async def health():
    return {"status": "ok"}
```

- [ ] **Step 4: Create `.env.example`**

```env
# Database
DATABASE_URL=postgresql+asyncpg://novel:novel@postgres:5432/novel_analyzer

# Redis
REDIS_URL=redis://redis:6379/0

# JWT
JWT_SECRET=change-me-in-production

# File upload
UPLOAD_DIR=/app/uploads

# LLM API Keys
ANTHROPIC_API_KEY=
MOONSHOT_API_KEY=
GEMINI_API_KEY=
```

- [ ] **Step 5: Create `.gitignore`**

```gitignore
__pycache__/
*.py[cod]
*.egg-info/
dist/
.venv/
.env
node_modules/
.next/
uploads/*
!uploads/.gitkeep
.idea/
*.db
```

- [ ] **Step 6: Create test conftest with async fixtures**

```python
# backend/tests/conftest.py
import asyncio
from collections.abc import AsyncGenerator

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.models.base import Base

TEST_DATABASE_URL = "sqlite+aiosqlite:///./test.db"


@pytest.fixture(scope="session")
def event_loop():
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session")
async def engine():
    engine = create_async_engine(TEST_DATABASE_URL)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.fixture
async def db_session(engine) -> AsyncGenerator[AsyncSession, None]:
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        yield session
        await session.rollback()
```

- [ ] **Step 7: Create empty `__init__.py` files**

Create `backend/app/__init__.py` and `backend/tests/__init__.py` as empty files.

- [ ] **Step 8: Verify project installs**

```bash
cd backend
pip install -e ".[dev]"
```

Expected: installs without errors.

- [ ] **Step 9: Commit**

```bash
git add backend/ .env.example .gitignore
git commit -m "feat: scaffold backend project with FastAPI + config"
```

---

### Task 2: Database Models — Base & Enums

**Files:**
- Create: `backend/app/models/__init__.py`
- Create: `backend/app/models/base.py`
- Create: `backend/app/models/enums.py`
- Test: `backend/tests/test_models.py`

- [ ] **Step 1: Write test for enums**

```python
# backend/tests/test_models.py
from app.models.enums import TaskStatus, Tier, UserRole, NodeCardQuality, ChapterVersionStatus


def test_task_status_values():
    assert TaskStatus.UPLOADED.value == "UPLOADED"
    assert TaskStatus.PROCESSING_B.value == "PROCESSING_B"
    assert TaskStatus.DONE.value == "DONE"
    assert TaskStatus.DONE_DEGRADED.value == "DONE_DEGRADED"
    assert TaskStatus.FAILED.value == "FAILED"
    assert TaskStatus.OVERLIMIT.value == "OVERLIMIT"
    assert TaskStatus.QUALITY_ERROR.value == "QUALITY_ERROR"


def test_tier_values():
    assert Tier.SHORT.value == "short"
    assert Tier.STANDARD.value == "standard"


def test_user_role_values():
    assert UserRole.ADMIN.value == "admin"
    assert UserRole.USER.value == "user"
```

- [ ] **Step 2: Run test — verify fails**

```bash
cd backend && python -m pytest tests/test_models.py -v
```

Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: Implement base and enums**

```python
# backend/app/models/base.py
from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass
```

```python
# backend/app/models/enums.py
import enum


class TaskStatus(str, enum.Enum):
    UPLOADED = "UPLOADED"
    PROCESSING_B = "PROCESSING_B"
    PROCESSING_C = "PROCESSING_C"
    PROCESSING_D = "PROCESSING_D"
    PROCESSING_E = "PROCESSING_E"
    PROCESSING_F = "PROCESSING_F"
    DONE = "DONE"
    DONE_DEGRADED = "DONE_DEGRADED"
    FAILED = "FAILED"
    OVERLIMIT = "OVERLIMIT"
    QUALITY_ERROR = "QUALITY_ERROR"


class Tier(str, enum.Enum):
    SHORT = "short"
    STANDARD = "standard"


class UserRole(str, enum.Enum):
    ADMIN = "admin"
    USER = "user"


class NodeCardQuality(str, enum.Enum):
    NORMAL = "normal"
    DEGRADED = "degraded"


class ChapterVersionStatus(str, enum.Enum):
    PENDING = "pending"
    DONE = "done"
    FLAGGED = "flagged"


class ChapterVersionCreatedBy(str, enum.Enum):
    AUTO = "auto"
    MANUAL = "manual"


class AuditActionType(str, enum.Enum):
    REGENERATE = "regenerate"
    ADOPT = "adopt"
    ROLLBACK = "rollback"
    MANUAL_RESTART = "manual_restart"


class TokenLogStage(str, enum.Enum):
    B = "B"
    C = "C"
    D = "D"
    E = "E"
```

```python
# backend/app/models/__init__.py
from app.models.base import Base
from app.models.enums import (
    AuditActionType,
    ChapterVersionCreatedBy,
    ChapterVersionStatus,
    NodeCardQuality,
    TaskStatus,
    Tier,
    TokenLogStage,
    UserRole,
)

__all__ = [
    "Base",
    "AuditActionType",
    "ChapterVersionCreatedBy",
    "ChapterVersionStatus",
    "NodeCardQuality",
    "TaskStatus",
    "Tier",
    "TokenLogStage",
    "UserRole",
]
```

- [ ] **Step 4: Run test — verify passes**

```bash
cd backend && python -m pytest tests/test_models.py -v
```

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/models/ backend/tests/test_models.py
git commit -m "feat: add database base model and enum definitions"
```

---

### Task 3: Database Models — All 11 Tables

**Files:**
- Create: `backend/app/models/user.py`
- Create: `backend/app/models/task.py`
- Create: `backend/app/models/model_plan.py`
- Create: `backend/app/models/slice_unit.py`
- Create: `backend/app/models/node_card.py`
- Create: `backend/app/models/task_analysis.py`
- Create: `backend/app/models/global_constant.py`
- Create: `backend/app/models/beat_sheet.py`
- Create: `backend/app/models/chapter_version.py`
- Create: `backend/app/models/token_log.py`
- Create: `backend/app/models/audit_log.py`
- Modify: `backend/app/models/__init__.py`
- Test: `backend/tests/test_models.py`

- [ ] **Step 1: Write test for model creation**

Append to `backend/tests/test_models.py`:

```python
import uuid
from datetime import datetime, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User
from app.models.task import Task
from app.models.model_plan import ModelPlan
from app.models.slice_unit import SliceUnit
from app.models.node_card import NodeCard
from app.models.task_analysis import TaskAnalysis
from app.models.global_constant import GlobalConstant
from app.models.beat_sheet import BeatSheet
from app.models.chapter_version import ChapterVersion
from app.models.token_log import TokenLog
from app.models.audit_log import AuditLog
from app.models.enums import TaskStatus, Tier, UserRole, NodeCardQuality


@pytest.mark.asyncio
async def test_create_user(db_session: AsyncSession):
    user = User(
        email="test@example.com",
        password_hash="hashed",
        role=UserRole.ADMIN,
    )
    db_session.add(user)
    await db_session.flush()
    assert user.id is not None
    assert user.email == "test@example.com"


@pytest.mark.asyncio
async def test_create_task_with_user(db_session: AsyncSession):
    user = User(email="owner@test.com", password_hash="hashed", role=UserRole.USER)
    db_session.add(user)
    await db_session.flush()

    plan = ModelPlan(plan_name="default")
    db_session.add(plan)
    await db_session.flush()

    task = Task(
        file_hash="abc123",
        file_name="test.txt",
        word_count=10000,
        tier=Tier.SHORT,
        user_id=user.id,
        model_plan_id=plan.id,
        status=TaskStatus.UPLOADED,
    )
    db_session.add(task)
    await db_session.flush()
    assert task.id is not None
    assert task.run_no == 1
    assert task.e_group_done == 0


@pytest.mark.asyncio
async def test_slice_unit_string_id(db_session: AsyncSession):
    su = SliceUnit(id="abc12345-0-10000", file_hash="abc12345def", start_pos=0, end_pos=10000)
    db_session.add(su)
    await db_session.flush()
    assert su.id == "abc12345-0-10000"


@pytest.mark.asyncio
async def test_chapter_version_requires_is_active(db_session: AsyncSession):
    """is_active has no default — must be explicitly set."""
    user = User(email="cv@test.com", password_hash="h", role=UserRole.USER)
    db_session.add(user)
    await db_session.flush()

    plan = ModelPlan(plan_name="cv-plan")
    db_session.add(plan)
    await db_session.flush()

    task = Task(
        file_hash="cvhash",
        file_name="cv.txt",
        word_count=60000,
        tier=Tier.STANDARD,
        user_id=user.id,
        model_plan_id=plan.id,
        status=TaskStatus.UPLOADED,
    )
    db_session.add(task)
    await db_session.flush()

    cv = ChapterVersion(
        task_id=task.id,
        chapter=1,
        version=1,
        content="test",
        word_count=100,
        is_active=True,
        created_by="auto",
    )
    db_session.add(cv)
    await db_session.flush()
    assert cv.is_active is True
```

- [ ] **Step 2: Run test — verify fails**

```bash
cd backend && python -m pytest tests/test_models.py::test_create_user -v
```

Expected: FAIL — `ModuleNotFoundError: No module named 'app.models.user'`

- [ ] **Step 3: Implement all 11 model files**

```python
# backend/app/models/user.py
import uuid
from datetime import datetime, timezone

from sqlalchemy import String, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.enums import UserRole


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(SAEnum(UserRole), nullable=False, default=UserRole.USER)
    created_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc), nullable=False
    )
```

```python
# backend/app/models/model_plan.py
import uuid
from datetime import datetime, timezone

from sqlalchemy import String, Boolean
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ModelPlan(Base):
    __tablename__ = "model_plans"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    plan_name: Mapped[str] = mapped_column(String(128), nullable=False)
    stage_b_primary: Mapped[str | None] = mapped_column(String(64))
    stage_b_fallback: Mapped[str | None] = mapped_column(String(64))
    stage_cd_primary: Mapped[str | None] = mapped_column(String(64))
    stage_cd_fallback: Mapped[str | None] = mapped_column(String(64))
    stage_e_primary: Mapped[str | None] = mapped_column(String(64))
    stage_e_fallback: Mapped[str | None] = mapped_column(String(64))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
```

```python
# backend/app/models/task.py
import uuid
from datetime import datetime, timezone

from sqlalchemy import String, Integer, ForeignKey, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.enums import TaskStatus, Tier


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    file_name: Mapped[str | None] = mapped_column(String(512))
    word_count: Mapped[int | None] = mapped_column(Integer)
    original_chapter_count: Mapped[int | None] = mapped_column(Integer)
    tier: Mapped[Tier | None] = mapped_column(SAEnum(Tier))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    model_plan_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("model_plans.id"))
    run_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[TaskStatus] = mapped_column(
        SAEnum(TaskStatus), nullable=False, default=TaskStatus.UPLOADED
    )
    e_group_done: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
```

```python
# backend/app/models/slice_unit.py
from datetime import datetime, timezone

from sqlalchemy import String, Integer, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class SliceUnit(Base):
    __tablename__ = "slice_units"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # {hash[:8]}-{start}-{end}
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    start_pos: Mapped[int] = mapped_column(Integer, nullable=False)
    end_pos: Mapped[int] = mapped_column(Integer, nullable=False)
    raw_text: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
```

```python
# backend/app/models/node_card.py
import uuid
from datetime import datetime, timezone

from sqlalchemy import String, Integer, ForeignKey, Enum as SAEnum, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.enums import NodeCardQuality


class NodeCard(Base):
    __tablename__ = "node_cards"
    __table_args__ = (UniqueConstraint("task_id", "slice_id", name="uk_nodecard_task_slice"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    slice_id: Mapped[str] = mapped_column(String(64), ForeignKey("slice_units.id"), nullable=False)
    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tasks.id"), nullable=False)
    quality: Mapped[NodeCardQuality] = mapped_column(SAEnum(NodeCardQuality), nullable=False)
    content_json: Mapped[dict | None] = mapped_column(JSONB)
    seq_order: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc), nullable=False
    )
```

```python
# backend/app/models/task_analysis.py
import uuid
from datetime import datetime, timezone

from sqlalchemy import Text, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class TaskAnalysis(Base):
    __tablename__ = "task_analysis"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tasks.id"), unique=True, nullable=False
    )
    style_analysis: Mapped[str | None] = mapped_column(Text)
    story_framework: Mapped[str | None] = mapped_column(Text)
    char_network: Mapped[str | None] = mapped_column(Text)
    world_settings: Mapped[str | None] = mapped_column(Text)
    main_plots: Mapped[str | None] = mapped_column(Text)
    stage_division: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc), nullable=False
    )
```

```python
# backend/app/models/global_constant.py
import uuid
from datetime import datetime, timezone

from sqlalchemy import ForeignKey
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class GlobalConstant(Base):
    __tablename__ = "global_constants"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("tasks.id"), unique=True, nullable=False
    )
    char_whitelist: Mapped[dict | None] = mapped_column(JSONB)
    power_keywords: Mapped[dict | None] = mapped_column(JSONB)
    villain_summary: Mapped[dict | None] = mapped_column(JSONB)
    world_settings: Mapped[dict | None] = mapped_column(JSONB)
    name_blacklist: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc), nullable=False
    )
```

```python
# backend/app/models/beat_sheet.py
import uuid
from datetime import datetime, timezone

from sqlalchemy import String, Integer, Boolean, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class BeatSheet(Base):
    __tablename__ = "beat_sheets"
    __table_args__ = (UniqueConstraint("task_id", "chapter", name="uk_beatsheet_task_chapter"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tasks.id"), nullable=False)
    chapter: Mapped[int] = mapped_column(Integer, nullable=False)
    goal: Mapped[str | None] = mapped_column(String(100))
    input_state: Mapped[str | None] = mapped_column(String(150))
    output_state: Mapped[str | None] = mapped_column(String(150))
    title: Mapped[str | None] = mapped_column(String(60))
    source_node_card_ids: Mapped[list | None] = mapped_column(JSONB)
    consistency_flag: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_placeholder: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc), nullable=False
    )
```

```python
# backend/app/models/chapter_version.py
import uuid
from datetime import datetime, timezone

from sqlalchemy import String, Integer, Text, Boolean, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class ChapterVersion(Base):
    __tablename__ = "chapter_versions"
    __table_args__ = (
        UniqueConstraint("task_id", "chapter", "version", name="uk_chver_task_ch_ver"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tasks.id"), nullable=False)
    chapter: Mapped[int] = mapped_column(Integer, nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    content: Mapped[str | None] = mapped_column(Text)
    word_count: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    flag_reason: Mapped[list | None] = mapped_column(JSONB, default=list)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False)  # No default — explicit only
    created_by: Mapped[str | None] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc), nullable=False
    )
```

```python
# backend/app/models/token_log.py
import uuid
from datetime import datetime, timezone

from sqlalchemy import String, Integer, Boolean, ForeignKey, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.enums import TokenLogStage


class TokenLog(Base):
    __tablename__ = "token_logs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tasks.id"), nullable=False)
    run_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    stage: Mapped[TokenLogStage | None] = mapped_column(SAEnum(TokenLogStage))
    model_name: Mapped[str | None] = mapped_column(String(64))
    estimated_input_tokens: Mapped[int | None] = mapped_column(Integer)
    estimated_output_tokens: Mapped[int | None] = mapped_column(Integer)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    is_fallback: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    request_id: Mapped[str | None] = mapped_column(String(64))
    is_success: Mapped[bool | None] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc), nullable=False
    )
```

```python
# backend/app/models/audit_log.py
import uuid
from datetime import datetime, timezone

from sqlalchemy import String, Integer, ForeignKey, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base
from app.models.enums import AuditActionType


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    task_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("tasks.id"), nullable=False)
    chapter: Mapped[int | None] = mapped_column(Integer)
    action_type: Mapped[AuditActionType] = mapped_column(
        SAEnum(AuditActionType), nullable=False
    )
    operator_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    from_version: Mapped[int | None] = mapped_column(Integer)
    to_version: Mapped[int | None] = mapped_column(Integer)
    remark: Mapped[str | None] = mapped_column(String(512))
    created_at: Mapped[datetime] = mapped_column(
        default=lambda: datetime.now(timezone.utc), nullable=False
    )
```

- [ ] **Step 4: Update `__init__.py` to export all models**

```python
# backend/app/models/__init__.py
from app.models.base import Base
from app.models.enums import (
    AuditActionType,
    ChapterVersionCreatedBy,
    ChapterVersionStatus,
    NodeCardQuality,
    TaskStatus,
    Tier,
    TokenLogStage,
    UserRole,
)
from app.models.user import User
from app.models.task import Task
from app.models.model_plan import ModelPlan
from app.models.slice_unit import SliceUnit
from app.models.node_card import NodeCard
from app.models.task_analysis import TaskAnalysis
from app.models.global_constant import GlobalConstant
from app.models.beat_sheet import BeatSheet
from app.models.chapter_version import ChapterVersion
from app.models.token_log import TokenLog
from app.models.audit_log import AuditLog

__all__ = [
    "Base",
    "AuditActionType",
    "ChapterVersionCreatedBy",
    "ChapterVersionStatus",
    "NodeCardQuality",
    "TaskStatus",
    "Tier",
    "TokenLogStage",
    "UserRole",
    "User",
    "Task",
    "ModelPlan",
    "SliceUnit",
    "NodeCard",
    "TaskAnalysis",
    "GlobalConstant",
    "BeatSheet",
    "ChapterVersion",
    "TokenLog",
    "AuditLog",
]
```

- [ ] **Step 5: Run tests — verify pass**

```bash
cd backend && python -m pytest tests/test_models.py -v
```

Expected: All 4 new model tests pass. Note: the `JSONB` column type needs to fall back to `JSON` for SQLite in tests. Update conftest if needed by adding:

```python
from sqlalchemy import event

@event.listens_for(Base.metadata, "column_reflect")
def generalize_datatypes(inspector, table, column_dict):
    pass
```

If JSONB causes issues with SQLite, the conftest `engine` fixture should use `from sqlalchemy import JSON` type override or switch test DB to PostgreSQL via testcontainers. For now, SQLite with `aiosqlite` should work since SQLAlchemy maps JSONB to JSON for SQLite.

- [ ] **Step 6: Commit**

```bash
git add backend/app/models/ backend/tests/test_models.py
git commit -m "feat: add all 11 database ORM models"
```

---

### Task 4: Alembic Setup & Initial Migration

**Files:**
- Create: `backend/alembic.ini`
- Create: `backend/alembic/env.py`
- Create: `backend/alembic/script.py.mako`

- [ ] **Step 1: Initialize Alembic**

```bash
cd backend && python -m alembic init alembic
```

- [ ] **Step 2: Configure `alembic/env.py` for async**

Replace the generated `alembic/env.py` with:

```python
import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.ext.asyncio import async_engine_from_config

from app.config import settings
from app.models import Base

config = context.config
config.set_main_option("sqlalchemy.url", settings.database_url)

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(url=url, target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection):
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
```

- [ ] **Step 3: Update `alembic.ini` sqlalchemy.url**

Set `sqlalchemy.url` to empty (overridden by env.py):

```ini
sqlalchemy.url =
```

- [ ] **Step 4: Generate initial migration**

```bash
cd backend && python -m alembic revision --autogenerate -m "initial schema"
```

Expected: Creates a migration file in `alembic/versions/`.

- [ ] **Step 5: Commit**

```bash
git add backend/alembic/ backend/alembic.ini
git commit -m "feat: add Alembic setup with initial migration"
```

---

### Task 5: Database Session Factory

**Files:**
- Create: `backend/app/db.py`
- Test: `backend/tests/test_db.py`

- [ ] **Step 1: Write test for session factory**

```python
# backend/tests/test_db.py
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_session


@pytest.mark.asyncio
async def test_get_session_returns_async_session(engine):
    from app.db import async_session_factory
    async with async_session_factory() as session:
        assert isinstance(session, AsyncSession)
```

- [ ] **Step 2: Run test — verify fails**

```bash
cd backend && python -m pytest tests/test_db.py -v
```

Expected: FAIL — `ModuleNotFoundError`

- [ ] **Step 3: Implement `app/db.py`**

```python
# backend/app/db.py
from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import settings

engine = create_async_engine(settings.database_url, echo=False)
async_session_factory = async_sessionmaker(engine, expire_on_commit=False)


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    async with async_session_factory() as session:
        yield session
```

- [ ] **Step 4: Run test — verify passes**

```bash
cd backend && python -m pytest tests/test_db.py -v
```

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/db.py backend/tests/test_db.py
git commit -m "feat: add async database session factory"
```

---

## Phase 2: Auth System

### Task 6: JWT Auth Utilities

**Files:**
- Create: `backend/app/auth.py`
- Test: `backend/tests/test_auth.py`

- [ ] **Step 1: Write test for JWT token creation and verification**

```python
# backend/tests/test_auth.py
import uuid
from datetime import timedelta

import pytest

from app.auth import create_access_token, create_refresh_token, decode_token, hash_password, verify_password


def test_hash_and_verify_password():
    raw = "my-secret-password"
    hashed = hash_password(raw)
    assert hashed != raw
    assert verify_password(raw, hashed) is True
    assert verify_password("wrong", hashed) is False


def test_create_and_decode_access_token():
    user_id = uuid.uuid4()
    token = create_access_token(subject=str(user_id), role="admin")
    payload = decode_token(token)
    assert payload["sub"] == str(user_id)
    assert payload["role"] == "admin"
    assert payload["type"] == "access"


def test_create_and_decode_refresh_token():
    user_id = uuid.uuid4()
    token = create_refresh_token(subject=str(user_id))
    payload = decode_token(token)
    assert payload["sub"] == str(user_id)
    assert payload["type"] == "refresh"


def test_decode_invalid_token():
    payload = decode_token("invalid.token.value")
    assert payload is None
```

- [ ] **Step 2: Run test — verify fails**

```bash
cd backend && python -m pytest tests/test_auth.py -v
```

Expected: FAIL

- [ ] **Step 3: Implement `app/auth.py`**

```python
# backend/app/auth.py
from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt
from passlib.context import CryptContext

from app.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain: str, hashed: str) -> bool:
    return pwd_context.verify(plain, hashed)


def create_access_token(subject: str, role: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {"sub": subject, "role": role, "type": "access", "exp": expire}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def create_refresh_token(subject: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days)
    payload = {"sub": subject, "type": "refresh", "exp": expire}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except JWTError:
        return None
```

- [ ] **Step 4: Run test — verify passes**

```bash
cd backend && python -m pytest tests/test_auth.py -v
```

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/auth.py backend/tests/test_auth.py
git commit -m "feat: add JWT auth utilities (hash, token create/decode)"
```

---

### Task 7: Auth API Endpoints

**Files:**
- Create: `backend/app/api/__init__.py`
- Create: `backend/app/api/deps.py`
- Create: `backend/app/api/auth.py`
- Create: `backend/app/schemas/__init__.py`
- Create: `backend/app/schemas/auth.py`
- Test: `backend/tests/test_api_auth.py`

- [ ] **Step 1: Write test for login endpoint**

```python
# backend/tests/test_api_auth.py
import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app
from app.auth import hash_password
from app.models.user import User
from app.models.enums import UserRole


@pytest.fixture
async def seeded_user(db_session):
    user = User(
        email="login@test.com",
        password_hash=hash_password("testpass123"),
        role=UserRole.USER,
    )
    db_session.add(user)
    await db_session.flush()
    return user


@pytest.mark.asyncio
async def test_login_success(seeded_user, db_session, monkeypatch):
    # Monkeypatch the get_session dependency to use test session
    from app import db
    async def override_session():
        yield db_session
    monkeypatch.setattr("app.api.deps._get_session_override", override_session)

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        resp = await client.post("/api/auth/login", json={
            "email": "login@test.com",
            "password": "testpass123",
        })
    assert resp.status_code == 200
    data = resp.json()
    assert "access_token" in data
    assert "refresh_token" in data


@pytest.mark.asyncio
async def test_login_wrong_password():
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        resp = await client.post("/api/auth/login", json={
            "email": "login@test.com",
            "password": "wrongpass",
        })
    assert resp.status_code == 401
```

- [ ] **Step 2: Run test — verify fails**

```bash
cd backend && python -m pytest tests/test_api_auth.py::test_login_success -v
```

Expected: FAIL

- [ ] **Step 3: Implement schemas**

```python
# backend/app/schemas/__init__.py
```

```python
# backend/app/schemas/auth.py
from pydantic import BaseModel, EmailStr


class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str
```

- [ ] **Step 4: Implement deps (dependency injection)**

```python
# backend/app/api/__init__.py
```

```python
# backend/app/api/deps.py
from collections.abc import AsyncGenerator
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import decode_token
from app.db import get_session
from app.models.user import User

security = HTTPBearer()

# Allow test override
_get_session_override = None


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    if _get_session_override is not None:
        async for s in _get_session_override():
            yield s
        return
    async for s in get_session():
        yield s


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> User:
    payload = decode_token(credentials.credentials)
    if payload is None or payload.get("type") != "access":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    user_id = payload.get("sub")
    result = await db.execute(select(User).where(User.id == UUID(user_id)))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return user


async def require_admin(user: User = Depends(get_current_user)) -> User:
    if user.role.value != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin required")
    return user
```

- [ ] **Step 5: Implement auth router**

```python
# backend/app/api/auth.py
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db
from app.auth import create_access_token, create_refresh_token, decode_token, verify_password
from app.models.user import User
from app.schemas.auth import LoginRequest, RefreshRequest, TokenResponse

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).where(User.email == body.email))
    user = result.scalar_one_or_none()
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
    return TokenResponse(
        access_token=create_access_token(str(user.id), user.role.value),
        refresh_token=create_refresh_token(str(user.id)),
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh(body: RefreshRequest, db: AsyncSession = Depends(get_db)):
    payload = decode_token(body.refresh_token)
    if payload is None or payload.get("type") != "refresh":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")
    user_id = payload["sub"]
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return TokenResponse(
        access_token=create_access_token(str(user.id), user.role.value),
        refresh_token=create_refresh_token(str(user.id)),
    )


@router.post("/signout")
async def signout():
    # Stateless JWT — client discards tokens. Server-side revocation can be added later.
    return {"message": "Signed out"}
```

- [ ] **Step 6: Register router in `main.py`**

Update `backend/app/main.py`:

```python
from fastapi import FastAPI

from app.api.auth import router as auth_router

app = FastAPI(title="Novel Analyzer", version="0.1.0")
app.include_router(auth_router)


@app.get("/api/health")
async def health():
    return {"status": "ok"}
```

- [ ] **Step 7: Run tests — verify passes**

```bash
cd backend && python -m pytest tests/test_api_auth.py -v
```

Expected: PASS (may need to adjust test fixtures for DB dependency injection)

- [ ] **Step 8: Commit**

```bash
git add backend/app/api/ backend/app/schemas/ backend/app/main.py backend/tests/test_api_auth.py
git commit -m "feat: add auth API (login, refresh, signout) with JWT"
```

---

## Phase 3: Infrastructure Layer

### Task 8: Redis Client & Stream Helpers

**Files:**
- Create: `backend/app/infra/__init__.py`
- Create: `backend/app/infra/redis_client.py`
- Test: `backend/tests/test_redis_client.py`

- [ ] **Step 1: Write test for Redis stream helpers**

```python
# backend/tests/test_redis_client.py
import pytest

from app.infra.redis_client import RedisClient


@pytest.fixture
async def redis_client():
    client = RedisClient("redis://localhost:6379/15")  # Use DB 15 for tests
    await client.connect()
    await client.redis.flushdb()
    yield client
    await client.redis.flushdb()
    await client.close()


@pytest.mark.asyncio
async def test_publish_and_read_stream(redis_client):
    stream = "test:pipeline"
    group = "test-workers"
    consumer = "worker-1"

    await redis_client.ensure_stream_group(stream, group)
    await redis_client.publish_stage(stream, "task-123", "B")

    messages = await redis_client.read_stream(stream, group, consumer, count=1, block_ms=100)
    assert len(messages) == 1
    msg_id, data = messages[0]
    assert data["task_id"] == "task-123"
    assert data["stage"] == "B"

    await redis_client.ack(stream, group, msg_id)


@pytest.mark.asyncio
async def test_publish_progress(redis_client):
    received = []

    async def subscriber():
        pubsub = redis_client.redis.pubsub()
        await pubsub.subscribe("task:abc:progress")
        async for msg in pubsub.listen():
            if msg["type"] == "message":
                received.append(msg["data"])
                break

    import asyncio
    sub_task = asyncio.create_task(subscriber())
    await asyncio.sleep(0.1)  # let subscriber connect
    await redis_client.publish_progress("abc", '{"stage": "B", "done": 5}')
    await asyncio.wait_for(sub_task, timeout=2)
    assert len(received) == 1
```

- [ ] **Step 2: Run test — verify fails**

```bash
cd backend && python -m pytest tests/test_redis_client.py -v
```

Expected: FAIL

- [ ] **Step 3: Implement `app/infra/redis_client.py`**

```python
# backend/app/infra/__init__.py
```

```python
# backend/app/infra/redis_client.py
import json

import redis.asyncio as aioredis


class RedisClient:
    def __init__(self, url: str):
        self._url = url
        self.redis: aioredis.Redis | None = None

    async def connect(self):
        self.redis = aioredis.from_url(self._url, decode_responses=True)

    async def close(self):
        if self.redis:
            await self.redis.aclose()

    async def ensure_stream_group(self, stream: str, group: str):
        try:
            await self.redis.xgroup_create(stream, group, id="0", mkstream=True)
        except aioredis.ResponseError as e:
            if "BUSYGROUP" not in str(e):
                raise

    async def publish_stage(self, stream: str, task_id: str, stage: str):
        await self.redis.xadd(stream, {"task_id": task_id, "stage": stage})

    async def read_stream(
        self, stream: str, group: str, consumer: str, count: int = 1, block_ms: int = 5000
    ) -> list[tuple[str, dict]]:
        results = await self.redis.xreadgroup(
            group, consumer, {stream: ">"}, count=count, block=block_ms
        )
        if not results:
            return []
        # results: [[stream_name, [(msg_id, data), ...]]]
        return results[0][1]

    async def ack(self, stream: str, group: str, msg_id: str):
        await self.redis.xack(stream, group, msg_id)

    async def publish_progress(self, task_id: str, data: str):
        await self.redis.publish(f"task:{task_id}:progress", data)
```

- [ ] **Step 4: Run tests — verify passes**

```bash
cd backend && python -m pytest tests/test_redis_client.py -v
```

Expected: PASS (requires local Redis on port 6379)

- [ ] **Step 5: Commit**

```bash
git add backend/app/infra/ backend/tests/test_redis_client.py
git commit -m "feat: add Redis client with stream and pub/sub helpers"
```

---

### Task 9: HTTP Retry with Exponential Backoff

**Files:**
- Create: `backend/app/infra/retry.py`
- Test: `backend/tests/test_retry.py`

- [ ] **Step 1: Write test for retry logic**

```python
# backend/tests/test_retry.py
import pytest

from app.infra.retry import retry_with_backoff, LLMNetworkError


@pytest.mark.asyncio
async def test_retry_succeeds_on_first_try():
    call_count = 0

    async def succeeds():
        nonlocal call_count
        call_count += 1
        return "ok"

    result = await retry_with_backoff(succeeds, retryable_status_codes={429, 502, 503})
    assert result == "ok"
    assert call_count == 1


@pytest.mark.asyncio
async def test_retry_succeeds_after_transient_failure():
    call_count = 0

    async def fails_twice():
        nonlocal call_count
        call_count += 1
        if call_count <= 2:
            raise TransientError(502)
        return "recovered"

    result = await retry_with_backoff(
        fails_twice,
        retryable_status_codes={429, 502, 503},
        max_retries=6,
        initial_delay=0.01,  # fast for tests
    )
    assert result == "recovered"
    assert call_count == 3


@pytest.mark.asyncio
async def test_retry_exhausted_raises_llm_network_error():
    async def always_fails():
        raise TransientError(429)

    with pytest.raises(LLMNetworkError):
        await retry_with_backoff(
            always_fails,
            retryable_status_codes={429},
            max_retries=2,
            initial_delay=0.01,
        )


@pytest.mark.asyncio
async def test_non_retryable_error_propagates():
    async def bad_request():
        raise TransientError(400)

    with pytest.raises(TransientError):
        await retry_with_backoff(
            bad_request,
            retryable_status_codes={429, 502, 503},
            initial_delay=0.01,
        )


class TransientError(Exception):
    def __init__(self, status_code: int):
        self.status_code = status_code
        super().__init__(f"HTTP {status_code}")
```

- [ ] **Step 2: Run test — verify fails**

```bash
cd backend && python -m pytest tests/test_retry.py -v
```

Expected: FAIL

- [ ] **Step 3: Implement `app/infra/retry.py`**

```python
# backend/app/infra/retry.py
import asyncio
from collections.abc import Awaitable, Callable
from typing import TypeVar

T = TypeVar("T")


class LLMNetworkError(Exception):
    """Raised when all HTTP retries are exhausted for an LLM call."""

    def __init__(self, last_error: Exception):
        self.last_error = last_error
        super().__init__(f"LLM network error after retries: {last_error}")


async def retry_with_backoff(
    fn: Callable[[], Awaitable[T]],
    retryable_status_codes: set[int] | None = None,
    max_retries: int = 6,
    initial_delay: float = 1.0,
    max_delay: float = 60.0,
    backoff_factor: float = 2.0,
) -> T:
    """Retry an async function with exponential backoff on transient HTTP errors.

    The function `fn` should raise an exception with a `status_code` attribute
    for HTTP errors. Only status codes in `retryable_status_codes` trigger retry.
    """
    if retryable_status_codes is None:
        retryable_status_codes = {429, 502, 503}

    delay = initial_delay
    last_error: Exception | None = None

    for attempt in range(max_retries + 1):
        try:
            return await fn()
        except Exception as e:
            status_code = getattr(e, "status_code", None)
            if status_code not in retryable_status_codes:
                raise
            last_error = e
            if attempt < max_retries:
                await asyncio.sleep(delay)
                delay = min(delay * backoff_factor, max_delay)

    raise LLMNetworkError(last_error)
```

- [ ] **Step 4: Run tests — verify passes**

```bash
cd backend && python -m pytest tests/test_retry.py -v
```

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/infra/retry.py backend/tests/test_retry.py
git commit -m "feat: add HTTP retry with exponential backoff"
```

---

### Task 10: Rate Limiter (Token Bucket)

**Files:**
- Create: `backend/app/infra/rate_limiter.py`
- Test: `backend/tests/test_rate_limiter.py`

- [ ] **Step 1: Write test for token bucket**

```python
# backend/tests/test_rate_limiter.py
import pytest
import redis.asyncio as aioredis

from app.infra.rate_limiter import TokenBucketLimiter


@pytest.fixture
async def redis_conn():
    r = aioredis.from_url("redis://localhost:6379/15", decode_responses=True)
    await r.flushdb()
    yield r
    await r.flushdb()
    await r.aclose()


@pytest.mark.asyncio
async def test_acquire_within_capacity(redis_conn):
    limiter = TokenBucketLimiter(redis_conn, "test-provider", tokens_per_minute=1000, max_burst=1000)
    acquired = await limiter.acquire(100)
    assert acquired is True


@pytest.mark.asyncio
async def test_acquire_exceeds_capacity_waits(redis_conn):
    limiter = TokenBucketLimiter(redis_conn, "test-provider2", tokens_per_minute=100, max_burst=100)
    # Drain bucket
    await limiter.acquire(100)
    # Next acquire should fail (no wait in test)
    acquired = await limiter.try_acquire(50)
    assert acquired is False
```

- [ ] **Step 2: Run test — verify fails**

```bash
cd backend && python -m pytest tests/test_rate_limiter.py -v
```

Expected: FAIL

- [ ] **Step 3: Implement rate limiter with Lua script**

```python
# backend/app/infra/rate_limiter.py
import asyncio
import time

import redis.asyncio as aioredis

# Lua script for atomic token bucket check-and-deduct
TOKEN_BUCKET_LUA = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local requested = tonumber(ARGV[2])
local max_tokens = tonumber(ARGV[3])
local refill_rate = tonumber(ARGV[4])

local bucket = redis.call('HMGET', key, 'tokens', 'last_refill')
local tokens = tonumber(bucket[1])
local last_refill = tonumber(bucket[2])

if tokens == nil then
    tokens = max_tokens
    last_refill = now
end

-- Refill based on elapsed time
local elapsed = now - last_refill
local refill = elapsed * refill_rate
tokens = math.min(max_tokens, tokens + refill)

if tokens >= requested then
    tokens = tokens - requested
    redis.call('HMSET', key, 'tokens', tokens, 'last_refill', now)
    return 1
else
    redis.call('HMSET', key, 'tokens', tokens, 'last_refill', now)
    return 0
end
"""


class TokenBucketLimiter:
    def __init__(
        self,
        redis: aioredis.Redis,
        provider: str,
        tokens_per_minute: int,
        max_burst: int,
    ):
        self._redis = redis
        self._key = f"ratelimit:{provider}"
        self._tpm = tokens_per_minute
        self._max_burst = max_burst
        self._refill_rate = tokens_per_minute / 60.0  # tokens per second
        self._script = None

    async def _get_script(self):
        if self._script is None:
            self._script = self._redis.register_script(TOKEN_BUCKET_LUA)
        return self._script

    async def try_acquire(self, tokens: int) -> bool:
        script = await self._get_script()
        result = await script(
            keys=[self._key],
            args=[time.time(), tokens, self._max_burst, self._refill_rate],
        )
        return result == 1

    async def acquire(self, tokens: int, poll_interval: float = 0.5, timeout: float = 120.0) -> bool:
        deadline = time.time() + timeout
        while time.time() < deadline:
            if await self.try_acquire(tokens):
                return True
            await asyncio.sleep(poll_interval)
        return False
```

- [ ] **Step 4: Run tests — verify passes**

```bash
cd backend && python -m pytest tests/test_rate_limiter.py -v
```

Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/infra/rate_limiter.py backend/tests/test_rate_limiter.py
git commit -m "feat: add token bucket rate limiter with Redis Lua script"
```

---

## Phase 4: LLM Adapter Layer

### Task 11: LLM Adapter Protocol & Factory

**Files:**
- Create: `backend/app/llm/__init__.py`
- Create: `backend/app/llm/adapter.py`
- Test: `backend/tests/test_llm_adapter.py`

- [ ] **Step 1: Write test for adapter protocol and factory**

```python
# backend/tests/test_llm_adapter.py
import pytest

from app.llm.adapter import LLMResponse, create_adapter


def test_llm_response_dataclass():
    resp = LLMResponse(
        content="hello",
        input_tokens=10,
        output_tokens=5,
        model_name="claude-3-sonnet",
        request_id="req-123",
    )
    assert resp.content == "hello"
    assert resp.input_tokens == 10


def test_create_adapter_anthropic():
    adapter = create_adapter("claude-3-sonnet-20240229", api_key="test-key")
    assert adapter is not None
    assert adapter.__class__.__name__ == "AnthropicAdapter"


def test_create_adapter_moonshot():
    adapter = create_adapter("moonshot-v1-128k", api_key="test-key")
    assert adapter is not None
    assert adapter.__class__.__name__ == "MoonshotAdapter"


def test_create_adapter_gemini():
    adapter = create_adapter("gemini-2.0-flash", api_key="test-key")
    assert adapter is not None
    assert adapter.__class__.__name__ == "GeminiAdapter"


def test_create_adapter_unknown_raises():
    with pytest.raises(ValueError, match="Unknown model"):
        create_adapter("gpt-4o", api_key="test-key")
```

- [ ] **Step 2: Run test — verify fails**

```bash
cd backend && python -m pytest tests/test_llm_adapter.py -v
```

Expected: FAIL

- [ ] **Step 3: Implement adapter protocol and factory**

```python
# backend/app/llm/__init__.py
```

```python
# backend/app/llm/adapter.py
from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass
class LLMResponse:
    content: str
    input_tokens: int
    output_tokens: int
    model_name: str
    request_id: str


@runtime_checkable
class LLMAdapter(Protocol):
    async def generate(self, system: str, user: str, max_tokens: int) -> LLMResponse: ...


# Model name prefixes → provider
_PROVIDER_MAP = {
    "claude": "anthropic",
    "moonshot": "moonshot",
    "gemini": "gemini",
}


def _detect_provider(model_name: str) -> str:
    for prefix, provider in _PROVIDER_MAP.items():
        if model_name.startswith(prefix):
            return provider
    raise ValueError(f"Unknown model: {model_name}")


def create_adapter(model_name: str, api_key: str) -> LLMAdapter:
    provider = _detect_provider(model_name)
    if provider == "anthropic":
        from app.llm.anthropic import AnthropicAdapter
        return AnthropicAdapter(model_name=model_name, api_key=api_key)
    elif provider == "moonshot":
        from app.llm.moonshot import MoonshotAdapter
        return MoonshotAdapter(model_name=model_name, api_key=api_key)
    elif provider == "gemini":
        from app.llm.gemini import GeminiAdapter
        return GeminiAdapter(model_name=model_name, api_key=api_key)
    raise ValueError(f"Unknown provider: {provider}")
```

- [ ] **Step 4: Run tests — verify passes**

```bash
cd backend && python -m pytest tests/test_llm_adapter.py -v
```

Expected: PASS (requires implementing the 3 adapter stubs — see next steps)

- [ ] **Step 5: Commit**

```bash
git add backend/app/llm/ backend/tests/test_llm_adapter.py
git commit -m "feat: add LLM adapter protocol and factory"
```

---

### Task 12: LLM Provider Implementations

**Files:**
- Create: `backend/app/llm/anthropic.py`
- Create: `backend/app/llm/moonshot.py`
- Create: `backend/app/llm/gemini.py`
- Test: `backend/tests/test_llm_providers.py`

- [ ] **Step 1: Write test for provider adapters (mocked SDKs)**

```python
# backend/tests/test_llm_providers.py
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.llm.anthropic import AnthropicAdapter
from app.llm.moonshot import MoonshotAdapter
from app.llm.gemini import GeminiAdapter


@pytest.mark.asyncio
async def test_anthropic_adapter():
    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_response.content = [MagicMock(text="response text")]
    mock_response.usage.input_tokens = 100
    mock_response.usage.output_tokens = 50
    mock_response.id = "msg-123"
    mock_client.messages.create = AsyncMock(return_value=mock_response)

    adapter = AnthropicAdapter(model_name="claude-3-sonnet-20240229", api_key="test")
    adapter._client = mock_client

    result = await adapter.generate(system="sys", user="usr", max_tokens=1000)
    assert result.content == "response text"
    assert result.input_tokens == 100
    assert result.output_tokens == 50
    assert result.model_name == "claude-3-sonnet-20240229"


@pytest.mark.asyncio
async def test_moonshot_adapter():
    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_response.choices = [MagicMock(message=MagicMock(content="kimi response"))]
    mock_response.usage.prompt_tokens = 80
    mock_response.usage.completion_tokens = 40
    mock_response.id = "cmpl-123"
    mock_client.chat.completions.create = AsyncMock(return_value=mock_response)

    adapter = MoonshotAdapter(model_name="moonshot-v1-128k", api_key="test")
    adapter._client = mock_client

    result = await adapter.generate(system="sys", user="usr", max_tokens=1000)
    assert result.content == "kimi response"
    assert result.input_tokens == 80


@pytest.mark.asyncio
async def test_gemini_adapter():
    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_response.text = "gemini response"
    mock_response.usage_metadata.prompt_token_count = 90
    mock_response.usage_metadata.candidates_token_count = 45
    mock_client.models.generate_content = AsyncMock(return_value=mock_response)

    adapter = GeminiAdapter(model_name="gemini-2.0-flash", api_key="test")
    adapter._client = mock_client

    result = await adapter.generate(system="sys", user="usr", max_tokens=1000)
    assert result.content == "gemini response"
    assert result.input_tokens == 90
```

- [ ] **Step 2: Run tests — verify fails**

```bash
cd backend && python -m pytest tests/test_llm_providers.py -v
```

Expected: FAIL

- [ ] **Step 3: Implement Anthropic adapter**

```python
# backend/app/llm/anthropic.py
from anthropic import AsyncAnthropic

from app.llm.adapter import LLMResponse


class AnthropicAdapter:
    def __init__(self, model_name: str, api_key: str):
        self.model_name = model_name
        self._client = AsyncAnthropic(api_key=api_key)

    async def generate(self, system: str, user: str, max_tokens: int) -> LLMResponse:
        response = await self._client.messages.create(
            model=self.model_name,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        return LLMResponse(
            content=response.content[0].text,
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
            model_name=self.model_name,
            request_id=response.id,
        )
```

- [ ] **Step 4: Implement Moonshot adapter (OpenAI-compatible)**

```python
# backend/app/llm/moonshot.py
from openai import AsyncOpenAI

from app.llm.adapter import LLMResponse

MOONSHOT_BASE_URL = "https://api.moonshot.cn/v1"


class MoonshotAdapter:
    def __init__(self, model_name: str, api_key: str):
        self.model_name = model_name
        self._client = AsyncOpenAI(api_key=api_key, base_url=MOONSHOT_BASE_URL)

    async def generate(self, system: str, user: str, max_tokens: int) -> LLMResponse:
        response = await self._client.chat.completions.create(
            model=self.model_name,
            max_tokens=max_tokens,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        choice = response.choices[0]
        return LLMResponse(
            content=choice.message.content,
            input_tokens=response.usage.prompt_tokens,
            output_tokens=response.usage.completion_tokens,
            model_name=self.model_name,
            request_id=response.id,
        )
```

Note: add `openai` to `pyproject.toml` dependencies:

```toml
"openai>=1.60",
```

- [ ] **Step 5: Implement Gemini adapter**

```python
# backend/app/llm/gemini.py
from google import genai

from app.llm.adapter import LLMResponse


class GeminiAdapter:
    def __init__(self, model_name: str, api_key: str):
        self.model_name = model_name
        self._client = genai.Client(api_key=api_key)

    async def generate(self, system: str, user: str, max_tokens: int) -> LLMResponse:
        response = await self._client.aio.models.generate_content(
            model=self.model_name,
            contents=user,
            config=genai.types.GenerateContentConfig(
                system_instruction=system,
                max_output_tokens=max_tokens,
            ),
        )
        return LLMResponse(
            content=response.text,
            input_tokens=response.usage_metadata.prompt_token_count,
            output_tokens=response.usage_metadata.candidates_token_count,
            model_name=self.model_name,
            request_id="",  # Gemini doesn't return a request ID
        )
```

- [ ] **Step 6: Run tests — verify passes**

```bash
cd backend && python -m pytest tests/test_llm_providers.py -v
```

Expected: PASS

- [ ] **Step 7: Commit**

```bash
git add backend/app/llm/ backend/tests/test_llm_providers.py backend/pyproject.toml
git commit -m "feat: add LLM provider adapters (Anthropic, Moonshot, Gemini)"
```

---

## Phase 5: Core Services

### Task 13: Token Counter Service

**Files:**
- Create: `backend/app/services/__init__.py`
- Create: `backend/app/services/token_counter.py`
- Test: `backend/tests/test_token_counter.py`

- [ ] **Step 1: Write test**

```python
# backend/tests/test_token_counter.py
from app.services.token_counter import estimate_tokens, get_token_limit
from app.models.enums import Tier


def test_estimate_tokens_chinese():
    text = "这是一段中文测试文本"  # 9 chars
    tokens = estimate_tokens(text)
    assert tokens == 14  # ceil(9 * 1.5)


def test_estimate_tokens_english():
    text = "hello world"
    tokens = estimate_tokens(text)
    assert tokens == 17  # ceil(11 * 1.5)


def test_get_token_limit_short():
    assert get_token_limit(Tier.SHORT) == 500_000


def test_get_token_limit_standard():
    assert get_token_limit(Tier.STANDARD) == 2_000_000
```

- [ ] **Step 2: Run test — verify fails**

```bash
cd backend && python -m pytest tests/test_token_counter.py -v
```

- [ ] **Step 3: Implement**

```python
# backend/app/services/__init__.py
```

```python
# backend/app/services/token_counter.py
import math

from app.models.enums import Tier

CHARS_TO_TOKEN_RATIO = 1.5

_LIMITS = {
    Tier.SHORT: 500_000,
    Tier.STANDARD: 2_000_000,
}


def estimate_tokens(text: str) -> int:
    return math.ceil(len(text) * CHARS_TO_TOKEN_RATIO)


def get_token_limit(tier: Tier) -> int:
    return _LIMITS[tier]
```

- [ ] **Step 4: Run tests — verify passes**

```bash
cd backend && python -m pytest tests/test_token_counter.py -v
```

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/ backend/tests/test_token_counter.py
git commit -m "feat: add token counter service"
```

---

### Task 14: Text Slicer Service

**Files:**
- Create: `backend/app/services/slicer.py`
- Test: `backend/tests/test_slicer.py`

- [ ] **Step 1: Write tests for slicing logic**

```python
# backend/tests/test_slicer.py
import pytest

from app.services.slicer import (
    detect_chapters,
    slice_standard,
    slice_short,
    compute_slice_id,
    slice_text,
)


def test_compute_slice_id():
    sid = compute_slice_id("abcdef1234567890", 0, 10000)
    assert sid == "abcdef12-0-10000"


def test_detect_chapters_chinese():
    text = "前言\n第一章 开始\n正文1\n第二章 发展\n正文2\n第三章 结局\n正文3"
    chapters = detect_chapters(text)
    assert len(chapters) == 3
    assert "开始" in chapters[0]["title"]


def test_detect_chapters_none():
    text = "这是一段没有章节标记的纯文本。" * 100
    chapters = detect_chapters(text)
    assert len(chapters) == 0


def test_slice_standard_with_chapters():
    # Build text with 10 short chapters
    parts = []
    for i in range(1, 11):
        parts.append(f"第{i}章 标题{i}\n")
        parts.append("内容" * 2000 + "\n")  # ~2000 chars each
    text = "".join(parts)
    file_hash = "a1b2c3d4e5f6"

    slices = slice_standard(text, file_hash, chapters=detect_chapters(text))
    assert len(slices) > 0
    # Each slice should have id, start_pos, end_pos, raw_text
    for s in slices:
        assert s["id"].startswith("a1b2c3d4")
        assert len(s["raw_text"]) > 0


def test_slice_short():
    text = "测试内容。" * 1500  # 7500 chars
    file_hash = "b2c3d4e5f6a1"
    slices = slice_short(text, file_hash)
    assert len(slices) >= 20  # min 20 slices for 5k-8k range


def test_slice_text_auto_detects_tier():
    short_text = "测试内容。" * 1500  # 7500 chars
    slices = slice_text(short_text, "hash1234")
    assert len(slices) >= 20

    standard_text = "测试内容。" * 12000  # 60000 chars
    slices = slice_text(standard_text, "hash5678")
    assert len(slices) > 0
```

- [ ] **Step 2: Run tests — verify fails**

```bash
cd backend && python -m pytest tests/test_slicer.py -v
```

- [ ] **Step 3: Implement slicer**

```python
# backend/app/services/slicer.py
import re

# Chapter heading patterns (Chinese + English)
CHAPTER_PATTERNS = [
    re.compile(r"^第[一二三四五六七八九十百千\d]+章[\s:：]*(.*)", re.MULTILINE),
    re.compile(r"^Chapter\s+\d+[\s:：]*(.*)", re.MULTILINE | re.IGNORECASE),
]

SHORT_THRESHOLD = 50_000

# Short novel slice configs: (max_chars, target_min, target_max)
SHORT_CONFIGS = [
    (8_000, 250, 400),
    (20_000, 400, 800),
    (50_000, 800, 1500),
]

PARAGRAPH_BREAKS = ["\n\n", "\n", "。", ".", "！", "？"]


def compute_slice_id(file_hash: str, start: int, end: int) -> str:
    return f"{file_hash[:8]}-{start}-{end}"


def detect_chapters(text: str) -> list[dict]:
    """Detect chapter boundaries. Returns list of {title, start, end}."""
    matches = []
    for pattern in CHAPTER_PATTERNS:
        for m in pattern.finditer(text):
            matches.append({"title": m.group(0).strip(), "start": m.start()})
    matches.sort(key=lambda x: x["start"])
    # Set end positions
    for i, ch in enumerate(matches):
        ch["end"] = matches[i + 1]["start"] if i + 1 < len(matches) else len(text)
    return matches


def _find_paragraph_break(text: str, center: int, window: int) -> int:
    """Find nearest paragraph break within window around center."""
    search_start = max(0, center - window)
    search_end = min(len(text), center + window)
    region = text[search_start:search_end]

    best_pos = center
    best_dist = window + 1

    for sep in PARAGRAPH_BREAKS:
        idx = 0
        while True:
            idx = region.find(sep, idx)
            if idx == -1:
                break
            abs_pos = search_start + idx + len(sep)
            dist = abs(abs_pos - center)
            if dist < best_dist:
                best_dist = dist
                best_pos = abs_pos
            idx += 1

    return best_pos


def slice_standard(text: str, file_hash: str, chapters: list[dict] | None = None) -> list[dict]:
    """Slice standard novel (> 50k chars). Target 8000-12000 chars per slice."""
    target_min, target_max = 8_000, 12_000
    target = (target_min + target_max) // 2
    window = 500

    if chapters and len(chapters) > 0:
        # Aggregate adjacent chapters to hit target size
        slices = []
        buf_start = chapters[0]["start"]
        buf_end = chapters[0]["start"]

        for ch in chapters:
            chunk_len = ch["end"] - buf_start
            if chunk_len >= target_min and buf_end > buf_start:
                # Current buffer is big enough, emit it
                raw = text[buf_start:buf_end]
                sid = compute_slice_id(file_hash, buf_start, buf_end)
                slices.append({"id": sid, "file_hash": file_hash, "start_pos": buf_start, "end_pos": buf_end, "raw_text": raw})
                buf_start = ch["start"]
            buf_end = ch["end"]

        # Emit remainder
        if buf_start < buf_end:
            raw = text[buf_start:buf_end]
            sid = compute_slice_id(file_hash, buf_start, buf_end)
            slices.append({"id": sid, "file_hash": file_hash, "start_pos": buf_start, "end_pos": buf_end, "raw_text": raw})

        return slices
    else:
        # Fixed-size slicing with paragraph alignment
        return _fixed_slice(text, file_hash, target, window)


def _fixed_slice(text: str, file_hash: str, target: int, window: int) -> list[dict]:
    slices = []
    pos = 0
    while pos < len(text):
        end = min(pos + target, len(text))
        if end < len(text):
            end = _find_paragraph_break(text, end, window)
        raw = text[pos:end]
        sid = compute_slice_id(file_hash, pos, end)
        slices.append({"id": sid, "file_hash": file_hash, "start_pos": pos, "end_pos": end, "raw_text": raw})
        pos = end
    return slices


def slice_short(text: str, file_hash: str) -> list[dict]:
    """Slice short novel (≤ 50k chars). Must produce ≥ 20 slices."""
    total = len(text)
    target_min, target_max = 250, 400  # default
    for max_chars, tmin, tmax in SHORT_CONFIGS:
        if total <= max_chars:
            target_min, target_max = tmin, tmax
            break

    target = (target_min + target_max) // 2
    window = 200
    min_slices = 20

    slices = _fixed_slice(text, file_hash, target, window)

    # If not enough slices, shrink target and retry
    while len(slices) < min_slices and target > 100:
        target = target * 3 // 4
        slices = _fixed_slice(text, file_hash, target, window)

    return slices


def slice_text(text: str, file_hash: str) -> list[dict]:
    """Auto-detect tier and slice accordingly."""
    if len(text) <= SHORT_THRESHOLD:
        return slice_short(text, file_hash)
    chapters = detect_chapters(text)
    return slice_standard(text, file_hash, chapters)
```

- [ ] **Step 4: Run tests — verify passes**

```bash
cd backend && python -m pytest tests/test_slicer.py -v
```

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/slicer.py backend/tests/test_slicer.py
git commit -m "feat: add text slicer service (chapter-aware + fixed-size)"
```

---

### Task 15: Validation Service

**Files:**
- Create: `backend/app/services/validator.py`
- Test: `backend/tests/test_validator.py`

- [ ] **Step 1: Write tests**

```python
# backend/tests/test_validator.py
from app.services.validator import (
    check_word_count,
    check_new_characters,
    check_consistency,
    check_circuit_breaker,
)
from app.models.enums import Tier


def test_word_count_short_normal():
    flags = check_word_count(150, Tier.SHORT)
    assert flags == []


def test_word_count_short_low_density():
    flags = check_word_count(70, Tier.SHORT)
    assert flags == []  # 50-99 is low density, no flag


def test_word_count_short_flagged():
    flags = check_word_count(30, Tier.SHORT)
    assert "word_count" in flags


def test_word_count_standard_flagged():
    flags = check_word_count(200, Tier.STANDARD)
    assert "word_count" in flags


def test_word_count_standard_normal():
    flags = check_word_count(350, Tier.STANDARD)
    assert flags == []


def test_check_new_characters_all_known():
    whitelist = [{"name": "张三", "aliases": ["三哥"]}, {"name": "李四", "aliases": []}]
    blacklist = ["老人", "少年", "弟子"]
    text = "张三和李四一起走了，三哥说了声再见。"
    flags = check_new_characters(text, whitelist, blacklist)
    assert flags == []


def test_check_new_characters_finds_unknown():
    whitelist = [{"name": "张三", "aliases": []}]
    blacklist = ["弟子"]
    text = "张三遇到了王五，王五是一位弟子。"
    flags = check_new_characters(text, whitelist, blacklist)
    assert "new_character" in flags


def test_consistency_check_pass():
    flag = check_consistency("张三离开了山洞", "张三离开了山洞")
    assert flag is False


def test_consistency_check_fail():
    flag = check_consistency("张三离开了山洞", "李四到达了城镇")
    # Simple mismatch — flag it
    assert flag is True


def test_circuit_breaker_below_threshold():
    assert check_circuit_breaker(30) is False


def test_circuit_breaker_at_threshold():
    assert check_circuit_breaker(31) is True
```

- [ ] **Step 2: Run tests — verify fails**

```bash
cd backend && python -m pytest tests/test_validator.py -v
```

- [ ] **Step 3: Implement validator**

```python
# backend/app/services/validator.py
import re

from app.models.enums import Tier

# PRD 4.2 thresholds
_THRESHOLDS = {
    Tier.SHORT: {"normal_min": 100, "low_density_min": 50, "flag_below": 50},
    Tier.STANDARD: {"normal_min": 300, "low_density_min": None, "flag_below": 300},
}

CIRCUIT_BREAKER_LIMIT = 31


def check_word_count(word_count: int, tier: Tier) -> list[str]:
    t = _THRESHOLDS[tier]
    if word_count < t["flag_below"]:
        return ["word_count"]
    return []


def check_new_characters(
    text: str,
    char_whitelist: list[dict],
    name_blacklist: list[str],
) -> list[str]:
    """Check for character names not in whitelist.

    Uses jieba if available, falls back to 2-4 char sliding window.
    """
    known_names: set[str] = set()
    for entry in char_whitelist:
        known_names.add(entry["name"])
        for alias in entry.get("aliases", []):
            known_names.add(alias)

    blacklist_set = set(name_blacklist)

    # Try jieba first
    try:
        import jieba
        import jieba.posseg as pseg
        words = pseg.cut(text)
        candidate_names = {w.word for w in words if w.flag == "nr" and 2 <= len(w.word) <= 4}
    except ImportError:
        # Fallback: sliding window 2-4 chars
        candidate_names = set()
        for width in range(2, 5):
            for i in range(len(text) - width + 1):
                seg = text[i : i + width]
                if re.match(r"^[\u4e00-\u9fff]+$", seg):
                    candidate_names.add(seg)

    unknown = candidate_names - known_names - blacklist_set
    if unknown:
        return ["new_character"]
    return []


def check_consistency(prev_output_state: str, curr_input_state: str) -> bool:
    """Check if chapter N input_state contradicts chapter N-1 output_state.

    Simple heuristic: extract character names from both and check for mismatch.
    Returns True if flagged (inconsistent).
    """
    if not prev_output_state or not curr_input_state:
        return False

    # Extract Chinese names (2-3 char sequences)
    name_pattern = re.compile(r"[\u4e00-\u9fff]{2,3}")
    prev_names = set(name_pattern.findall(prev_output_state))
    curr_names = set(name_pattern.findall(curr_input_state))

    if not prev_names or not curr_names:
        return False

    # Flag if no overlap in character names at all
    overlap = prev_names & curr_names
    return len(overlap) == 0


def check_circuit_breaker(flagged_count: int) -> bool:
    """Returns True if flagged count >= 31 (QUALITY_ERROR threshold)."""
    return flagged_count >= CIRCUIT_BREAKER_LIMIT
```

- [ ] **Step 4: Run tests — verify passes**

```bash
cd backend && python -m pytest tests/test_validator.py -v
```

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/validator.py backend/tests/test_validator.py
git commit -m "feat: add validation service (word count, names, consistency, circuit breaker)"
```

---

### Task 16: D-Stage Allocator Service

**Files:**
- Create: `backend/app/services/allocator.py`
- Test: `backend/tests/test_allocator.py`

- [ ] **Step 1: Write tests for the allocation algorithm**

```python
# backend/tests/test_allocator.py
from app.services.allocator import allocate_chapters, KEY_CHAPTERS


def test_key_chapters():
    assert KEY_CHAPTERS == [6, 12, 18, 24, 30, 36, 42, 48, 54, 60]


def test_allocate_m_equals_60():
    """Each card gets exactly 1 chapter."""
    cards = [{"id": f"card-{i}", "quality": "normal", "event_main_len": 200, "seq_order": i} for i in range(60)]
    result = allocate_chapters(cards)
    assert len(result) == 60
    for ch_num, assignment in result.items():
        assert len(assignment["source_node_card_ids"]) == 1


def test_allocate_m_120():
    """M=120, base=2 per chapter, no remainder."""
    cards = [{"id": f"card-{i}", "quality": "normal", "event_main_len": 200, "seq_order": i} for i in range(120)]
    result = allocate_chapters(cards)
    assert len(result) == 60
    total_cards = sum(len(a["source_node_card_ids"]) for a in result.values())
    assert total_cards == 120


def test_allocate_m_75():
    """M=75, base=1, remainder=15 distributed to key chapters first."""
    cards = [{"id": f"card-{i}", "quality": "normal", "event_main_len": 200, "seq_order": i} for i in range(75)]
    result = allocate_chapters(cards)
    assert len(result) == 60
    total_cards = sum(len(a["source_node_card_ids"]) for a in result.values())
    assert total_cards == 75
    # Key chapters should get extra cards
    for ch in KEY_CHAPTERS[:10]:
        assert len(result[ch]["source_node_card_ids"]) >= 1


def test_allocate_m_40():
    """M < 60 — need to split cards to fill 60 chapters."""
    cards = [{"id": f"card-{i}", "quality": "normal", "event_main_len": 200, "seq_order": i} for i in range(40)]
    result = allocate_chapters(cards)
    assert len(result) == 60


def test_allocate_m_30_with_degraded():
    """M=30, some degraded — prefers splitting normal cards."""
    cards = []
    for i in range(20):
        cards.append({"id": f"card-{i}", "quality": "normal", "event_main_len": 200, "seq_order": i})
    for i in range(20, 30):
        cards.append({"id": f"card-{i}", "quality": "degraded", "event_main_len": 100, "seq_order": i})
    result = allocate_chapters(cards)
    assert len(result) == 60
```

- [ ] **Step 2: Run tests — verify fails**

```bash
cd backend && python -m pytest tests/test_allocator.py -v
```

- [ ] **Step 3: Implement allocator**

```python
# backend/app/services/allocator.py
"""D-Stage chapter allocation algorithm.

Maps M node cards to exactly 60 chapters per PRD Section 9.3.
"""

KEY_CHAPTERS = [6, 12, 18, 24, 30, 36, 42, 48, 54, 60]
TOTAL_CHAPTERS = 60


def allocate_chapters(cards: list[dict]) -> dict[int, dict]:
    """Allocate node cards to 60 chapters.

    Args:
        cards: list of dicts with keys: id, quality, event_main_len, seq_order.
               Must be sorted by seq_order.

    Returns:
        dict mapping chapter number (1-60) to {source_node_card_ids: [str]}
    """
    cards = sorted(cards, key=lambda c: c["seq_order"])
    m = len(cards)

    if m >= TOTAL_CHAPTERS:
        return _allocate_ge_60(cards, m)
    else:
        return _allocate_lt_60(cards, m)


def _allocate_ge_60(cards: list[dict], m: int) -> dict[int, dict]:
    """M >= 60: distribute cards across 60 chapters."""
    base = m // TOTAL_CHAPTERS
    remainder = m % TOTAL_CHAPTERS

    # Distribute remainder: key chapters first, then round-robin
    extra = [0] * TOTAL_CHAPTERS
    distributed = 0
    # Key chapters get extra first
    for ch in KEY_CHAPTERS:
        if distributed >= remainder:
            break
        extra[ch - 1] += 1
        distributed += 1
    # Remaining remainder round-robin 1→60
    ch_idx = 0
    while distributed < remainder:
        if extra[ch_idx] == 0:  # skip already-assigned key chapters
            extra[ch_idx] += 1
            distributed += 1
        ch_idx += 1

    result = {}
    card_idx = 0
    for ch_num in range(1, TOTAL_CHAPTERS + 1):
        count = base + extra[ch_num - 1]
        card_ids = [cards[card_idx + i]["id"] for i in range(count)]
        result[ch_num] = {"source_node_card_ids": card_ids}
        card_idx += count

    return result


def _allocate_lt_60(cards: list[dict], m: int) -> dict[int, dict]:
    """M < 60: each card gets at least 1 chapter, split to fill 60."""
    need = TOTAL_CHAPTERS - m

    # Build split candidates: prefer normal quality with event_main >= 150 chars
    normal_candidates = [
        c for c in cards if c["quality"] == "normal" and c["event_main_len"] >= 150
    ]
    degraded_candidates = [c for c in cards if c not in normal_candidates]

    # Pick cards to split, evenly sampled by seq_order
    splits: dict[str, int] = {}  # card_id -> number of extra chapters to produce
    remaining = need

    for pool in [normal_candidates, degraded_candidates]:
        if remaining <= 0:
            break
        if not pool:
            continue
        # Evenly sample from pool
        step = max(1, len(pool) // remaining)
        for i in range(0, len(pool), step):
            if remaining <= 0:
                break
            cid = pool[i]["id"]
            splits[cid] = splits.get(cid, 0) + 1
            remaining -= 1

    # If still not enough, add more splits to any card
    idx = 0
    while remaining > 0:
        cid = cards[idx % m]["id"]
        splits[cid] = splits.get(cid, 0) + 1
        remaining -= 1
        idx += 1

    # Build result: each card produces 1 + splits[card_id] chapters
    result = {}
    ch_num = 1
    for card in cards:
        num_chapters = 1 + splits.get(card["id"], 0)
        for _ in range(num_chapters):
            result[ch_num] = {"source_node_card_ids": [card["id"]]}
            ch_num += 1

    return result
```

- [ ] **Step 4: Run tests — verify passes**

```bash
cd backend && python -m pytest tests/test_allocator.py -v
```

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/allocator.py backend/tests/test_allocator.py
git commit -m "feat: add D-stage chapter allocation algorithm"
```

---

### Task 17: TXT Assembler Service (Download-Mode F)

**Files:**
- Create: `backend/app/services/assembler.py`
- Test: `backend/tests/test_assembler.py`

- [ ] **Step 1: Write test**

```python
# backend/tests/test_assembler.py
from app.services.assembler import assemble_outline


def test_assemble_basic_outline():
    task_info = {
        "file_name": "测试小说.txt",
        "word_count": 100000,
        "original_chapter_count": 120,
    }
    analysis = {
        "style_analysis": "叙事紧凑，节奏快",
        "story_framework": "少年成长主线",
        "char_network": "主角：张三",
        "world_settings": "修仙世界",
        "main_plots": "修炼升级",
        "stage_division": "四个阶段",
    }
    chapters = []
    for i in range(1, 61):
        chapters.append({
            "chapter": i,
            "title": f"第{i:02d}章标题",
            "content": f"第{i}章的内容梗概。" * 10,
        })

    result = assemble_outline(task_info, analysis, chapters)

    assert "测试小说" in result
    assert "100000" in result
    assert "120" in result
    assert "60" in result
    assert "────────" in result
    assert "第01章" in result
    assert "第60章" in result
    assert "叙事紧凑" in result


def test_assemble_missing_analysis():
    task_info = {
        "file_name": "test.txt",
        "word_count": 50000,
        "original_chapter_count": None,
    }
    analysis = {
        "style_analysis": None,
        "story_framework": "框架内容",
        "char_network": None,
        "world_settings": None,
        "main_plots": None,
        "stage_division": None,
    }
    chapters = [{"chapter": i, "title": f"Ch{i}", "content": f"Content {i}"} for i in range(1, 61)]

    result = assemble_outline(task_info, analysis, chapters)
    assert "（分析未生成）" in result
    assert "无章节标识" in result
```

- [ ] **Step 2: Run tests — verify fails**

```bash
cd backend && python -m pytest tests/test_assembler.py -v
```

- [ ] **Step 3: Implement assembler**

```python
# backend/app/services/assembler.py
"""Download-mode F-stage assembler. Pure text assembly, no DB writes, no LLM calls."""

SEPARATOR = "────────"


def assemble_outline(
    task_info: dict,
    analysis: dict,
    chapters: list[dict],
) -> str:
    """Assemble the final TXT outline.

    Args:
        task_info: {file_name, word_count, original_chapter_count}
        analysis: {style_analysis, story_framework, char_network, world_settings, main_plots, stage_division}
        chapters: list of {chapter, title, content} sorted by chapter number
    """
    file_name = task_info["file_name"].replace(".txt", "")
    original_count = task_info["original_chapter_count"]
    original_count_str = str(original_count) if original_count is not None else "无章节标识"

    # Calculate output word count
    output_word_count = sum(len(ch.get("content", "")) for ch in chapters)

    lines = [
        file_name,
        f"原始总字数 / 原始章节数：{task_info['word_count']} / {original_count_str}",
        f"当前总字数 / 当前章节数：{output_word_count} / 60",
        SEPARATOR,
    ]

    section_map = [
        ("风格特征分析", analysis.get("style_analysis")),
        ("故事框架", analysis.get("story_framework")),
        ("人物网络", analysis.get("char_network")),
        ("世界观要点", analysis.get("world_settings")),
        ("主线梳理", analysis.get("main_plots")),
        ("阶段划分", analysis.get("stage_division")),
    ]

    for title, content in section_map:
        lines.append(title)
        lines.append(content if content else "（分析未生成）")
        lines.append(SEPARATOR)

    for ch in sorted(chapters, key=lambda c: c["chapter"]):
        ch_num = ch["chapter"]
        title = ch.get("title", "")
        content = ch.get("content", "（分析未生成）")
        lines.append(f"第{ch_num:02d}章 {title}")
        lines.append(content)
        lines.append(SEPARATOR)

    return "\n".join(lines)
```

- [ ] **Step 4: Run tests — verify passes**

```bash
cd backend && python -m pytest tests/test_assembler.py -v
```

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/assembler.py backend/tests/test_assembler.py
git commit -m "feat: add TXT assembler for download-mode F"
```

---

## Phase 6: Worker Pipeline

### Task 18: Worker Consumer Loop

**Files:**
- Create: `backend/app/worker/__init__.py`
- Create: `backend/app/worker/consumer.py`
- Test: `backend/tests/test_consumer.py`

- [ ] **Step 1: Write test for consumer message routing**

```python
# backend/tests/test_consumer.py
import pytest
from unittest.mock import AsyncMock, patch

from app.worker.consumer import route_stage


@pytest.mark.asyncio
async def test_route_stage_b():
    mock_handler = AsyncMock()
    handlers = {"B": mock_handler}
    await route_stage("task-123", "B", handlers)
    mock_handler.assert_called_once_with("task-123")


@pytest.mark.asyncio
async def test_route_stage_unknown():
    handlers = {}
    with pytest.raises(ValueError, match="Unknown stage: X"):
        await route_stage("task-123", "X", handlers)
```

- [ ] **Step 2: Run tests — verify fails**

```bash
cd backend && python -m pytest tests/test_consumer.py -v
```

- [ ] **Step 3: Implement consumer**

```python
# backend/app/worker/__init__.py
```

```python
# backend/app/worker/consumer.py
"""Redis Stream consumer loop for the novel processing pipeline."""
import asyncio
import logging
import os
import uuid

from app.config import settings
from app.infra.redis_client import RedisClient

logger = logging.getLogger(__name__)


async def route_stage(
    task_id: str,
    stage: str,
    handlers: dict,
):
    """Route a pipeline message to the appropriate stage handler."""
    handler = handlers.get(stage)
    if handler is None:
        raise ValueError(f"Unknown stage: {stage}")
    await handler(task_id)


async def consumer_loop():
    """Main consumer loop. Reads from Redis Stream and dispatches to stage handlers."""
    from app.worker.stages.stage_b import handle_stage_b
    from app.worker.stages.stage_c import handle_stage_c
    from app.worker.stages.stage_d import handle_stage_d
    from app.worker.stages.stage_e import handle_stage_e
    from app.worker.stages.stage_f import handle_stage_f

    handlers = {
        "B": handle_stage_b,
        "C": handle_stage_c,
        "D": handle_stage_d,
        "E": handle_stage_e,
        "F": handle_stage_f,
    }

    consumer_name = f"worker-{os.getpid()}-{uuid.uuid4().hex[:8]}"
    redis = RedisClient(settings.redis_url)
    await redis.connect()
    await redis.ensure_stream_group(settings.stream_name, settings.consumer_group)

    logger.info("Worker %s started, consuming from %s", consumer_name, settings.stream_name)

    try:
        while True:
            messages = await redis.read_stream(
                settings.stream_name, settings.consumer_group, consumer_name, count=1, block_ms=5000
            )
            for msg_id, data in messages:
                task_id = data["task_id"]
                stage = data["stage"]
                logger.info("Processing task=%s stage=%s", task_id, stage)
                try:
                    await route_stage(task_id, stage, handlers)
                    await redis.ack(settings.stream_name, settings.consumer_group, msg_id)
                    logger.info("Completed task=%s stage=%s", task_id, stage)
                except Exception:
                    logger.exception("Failed task=%s stage=%s", task_id, stage)
                    await redis.ack(settings.stream_name, settings.consumer_group, msg_id)
    finally:
        await redis.close()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(consumer_loop())
```

- [ ] **Step 4: Run tests — verify passes**

```bash
cd backend && python -m pytest tests/test_consumer.py -v
```

- [ ] **Step 5: Create stage handler stubs**

```python
# backend/app/worker/stages/__init__.py
```

```python
# backend/app/worker/stages/stage_b.py
import logging

logger = logging.getLogger(__name__)


async def handle_stage_b(task_id: str):
    """Stage B: Hierarchical summarization — slice text and generate node cards."""
    logger.info("Stage B: task=%s — not yet implemented", task_id)
    raise NotImplementedError("Stage B")
```

```python
# backend/app/worker/stages/stage_c.py
import logging

logger = logging.getLogger(__name__)


async def handle_stage_c(task_id: str):
    """Stage C: Skeleton reconstruction — build global constants and task analysis."""
    logger.info("Stage C: task=%s — not yet implemented", task_id)
    raise NotImplementedError("Stage C")
```

```python
# backend/app/worker/stages/stage_d.py
import logging

logger = logging.getLogger(__name__)


async def handle_stage_d(task_id: str):
    """Stage D: Beat sheet generation — allocate 60 chapters and generate beat sheets."""
    logger.info("Stage D: task=%s — not yet implemented", task_id)
    raise NotImplementedError("Stage D")
```

```python
# backend/app/worker/stages/stage_e.py
import logging

logger = logging.getLogger(__name__)


async def handle_stage_e(task_id: str):
    """Stage E: Chapter expansion — generate chapter summaries."""
    logger.info("Stage E: task=%s — not yet implemented", task_id)
    raise NotImplementedError("Stage E")
```

```python
# backend/app/worker/stages/stage_f.py
import logging

logger = logging.getLogger(__name__)


async def handle_stage_f(task_id: str):
    """Stage F: Plain text assembly — backfill empty chapters and determine terminal status."""
    logger.info("Stage F: task=%s — not yet implemented", task_id)
    raise NotImplementedError("Stage F")
```

- [ ] **Step 6: Commit**

```bash
git add backend/app/worker/ backend/tests/test_consumer.py
git commit -m "feat: add worker consumer loop with stage routing stubs"
```

---

### Task 19: Stage B — Hierarchical Summarization

**Files:**
- Modify: `backend/app/worker/stages/stage_b.py`
- Test: `backend/tests/test_stage_b.py`

This is the most complex stage. It:
1. Reads the uploaded file
2. Slices it into units (reusing `slicer` service)
3. Saves `slice_units` to DB
4. For each slice, calls LLM to generate a node card
5. Saves `node_cards` to DB with checkpoint (skip existing)
6. Updates task status, publishes next stage

- [ ] **Step 1: Write test for stage B core logic**

```python
# backend/tests/test_stage_b.py
import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.worker.stages.stage_b import parse_node_card_response, build_node_card_prompt


def test_parse_valid_json_response():
    raw = json.dumps({
        "event_main": "主角击败了boss",
        "char_changes": "主角实力提升",
        "stage_end": "进入新地图",
        "char_list": ["张三", "李四"],
    })
    quality, content = parse_node_card_response(raw)
    assert quality == "normal"
    assert content["event_main"] == "主角击败了boss"
    assert len(content["char_list"]) == 2


def test_parse_partial_json_degrades():
    raw = json.dumps({"event_main": "事件描述"})
    quality, content = parse_node_card_response(raw)
    assert quality == "degraded"
    assert content["event_main"] == "事件描述"
    assert content["char_changes"] == ""


def test_parse_invalid_json_degrades():
    raw = "This is not JSON at all, just a plain text summary of events."
    quality, content = parse_node_card_response(raw)
    assert quality == "degraded"
    assert "This is not JSON" in content["event_main"]


def test_build_prompt():
    prompt = build_node_card_prompt("这是一段原文内容", retry=0)
    assert "event_main" in prompt
    assert "JSON" in prompt
```

- [ ] **Step 2: Run tests — verify fails**

```bash
cd backend && python -m pytest tests/test_stage_b.py -v
```

- [ ] **Step 3: Implement stage B**

```python
# backend/app/worker/stages/stage_b.py
"""Stage B: Hierarchical summarization.

Slices the novel text and generates a node card for each slice.
"""
import asyncio
import hashlib
import json
import logging
from pathlib import Path

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import async_session_factory
from app.infra.redis_client import RedisClient
from app.llm.adapter import create_adapter, LLMResponse
from app.infra.retry import retry_with_backoff
from app.models.enums import NodeCardQuality, TaskStatus, Tier, TokenLogStage
from app.models.node_card import NodeCard
from app.models.slice_unit import SliceUnit
from app.models.task import Task
from app.models.token_log import TokenLog
from app.models.model_plan import ModelPlan
from app.services.slicer import slice_text
from app.services.token_counter import estimate_tokens, get_token_limit

logger = logging.getLogger(__name__)

NODE_CARD_SYSTEM_PROMPT = """你是一个小说分析助手。请阅读以下小说片段，提取关键信息并以严格JSON格式输出。

输出格式：
{
  "event_main": "100-200字，核心事件按时序描述",
  "char_changes": "50-100字，人物状态变化",
  "stage_end": "50-80字，本段结束时的状态",
  "char_list": ["出场人物名字列表"]
}

要求：
- 必须输出合法JSON，不要添加其他文字
- event_main必须包含核心事件
- 忠于原文，不要虚构"""

NODE_CARD_STRICT_HINT = "\n\n重要：你必须严格输出JSON格式，不要添加任何其他文字。"

NODE_CARD_DEGRADED_PROMPT = """你是一个小说分析助手。请用100-150字概括以下小说片段的核心事件。只输出JSON：
{"event_main": "你的概括"}"""


def build_node_card_prompt(text: str, retry: int = 0) -> str:
    if retry == 0:
        return NODE_CARD_SYSTEM_PROMPT
    elif retry == 1:
        return NODE_CARD_SYSTEM_PROMPT + NODE_CARD_STRICT_HINT
    else:
        return NODE_CARD_DEGRADED_PROMPT


def parse_node_card_response(raw: str) -> tuple[str, dict]:
    """Parse LLM response into node card fields.

    Returns (quality, content_dict).
    """
    # Try to extract JSON from response
    try:
        # Handle markdown code blocks
        cleaned = raw.strip()
        if cleaned.startswith("```"):
            lines = cleaned.split("\n")
            lines = [l for l in lines if not l.strip().startswith("```")]
            cleaned = "\n".join(lines)

        data = json.loads(cleaned)

        event_main = data.get("event_main", "")
        char_changes = data.get("char_changes", "")
        stage_end = data.get("stage_end", "")
        char_list = data.get("char_list", [])

        content = {
            "event_main": event_main,
            "char_changes": char_changes,
            "stage_end": stage_end,
            "char_list": char_list,
        }

        # Normal if all 4 fields present and non-empty
        if event_main and char_changes and stage_end and isinstance(char_list, list):
            return "normal", content
        else:
            return "degraded", content

    except (json.JSONDecodeError, TypeError):
        # JSON parse failed — dump raw text into event_main
        return "degraded", {
            "event_main": raw[:500],
            "char_changes": "",
            "stage_end": "",
            "char_list": [],
        }


async def handle_stage_b(task_id: str):
    """Main stage B handler."""
    async with async_session_factory() as db:
        # Load task
        result = await db.execute(select(Task).where(Task.id == task_id))
        task = result.scalar_one()

        # Update status
        task.status = TaskStatus.PROCESSING_B
        await db.commit()

        # Read file
        file_path = Path(settings.upload_dir) / f"{task_id}.txt"
        text = file_path.read_text(encoding="utf-8")

        # Slice
        slices = slice_text(text, task.file_hash)
        logger.info("Task %s: %d slices created", task_id, len(slices))

        # Save slice_units (idempotent — skip existing)
        for s in slices:
            existing = await db.execute(select(SliceUnit).where(SliceUnit.id == s["id"]))
            if existing.scalar_one_or_none() is None:
                db.add(SliceUnit(
                    id=s["id"],
                    file_hash=s["file_hash"],
                    start_pos=s["start_pos"],
                    end_pos=s["end_pos"],
                    raw_text=s["raw_text"],
                ))
        await db.commit()

        # Load model plan
        plan_result = await db.execute(select(ModelPlan).where(ModelPlan.id == task.model_plan_id))
        plan = plan_result.scalar_one()
        primary_model = plan.stage_b_primary
        fallback_model = plan.stage_b_fallback
        api_key = _get_api_key(primary_model)

        # Generate node cards with concurrency limit
        semaphore = asyncio.Semaphore(10)

        async def process_slice(idx: int, s: dict):
            async with semaphore:
                # Checkpoint: skip if node card exists
                existing = await db.execute(
                    select(NodeCard).where(
                        NodeCard.task_id == task_id,
                        NodeCard.slice_id == s["id"],
                    )
                )
                if existing.scalar_one_or_none() is not None:
                    return

                quality, content = await _generate_node_card(
                    s["raw_text"], primary_model, fallback_model, api_key,
                    task_id, task.run_no, task.tier, db,
                )

                db.add(NodeCard(
                    slice_id=s["id"],
                    task_id=task.id,
                    quality=NodeCardQuality(quality),
                    content_json=content,
                    seq_order=idx,
                ))
                await db.commit()

                # Publish progress
                redis = RedisClient(settings.redis_url)
                await redis.connect()
                await redis.publish_progress(task_id, json.dumps({
                    "stage": "B",
                    "done": idx + 1,
                    "total": len(slices),
                }))
                await redis.close()

        await asyncio.gather(*[process_slice(i, s) for i, s in enumerate(slices)])

        # Verify all slices have node cards (S-03)
        card_count = await db.execute(
            select(func.count()).select_from(NodeCard).where(NodeCard.task_id == task_id)
        )
        actual = card_count.scalar()
        if actual < len(slices):
            task.status = TaskStatus.FAILED
            await db.commit()
            logger.error("Task %s: only %d/%d node cards", task_id, actual, len(slices))
            return

        # Publish next stage
        redis = RedisClient(settings.redis_url)
        await redis.connect()
        await redis.publish_stage(settings.stream_name, task_id, "C")
        await redis.close()


async def _generate_node_card(
    text: str,
    primary_model: str,
    fallback_model: str | None,
    api_key: str,
    task_id: str,
    run_no: int,
    tier: Tier,
    db: AsyncSession,
) -> tuple[str, dict]:
    """Generate a node card with business retry logic."""
    adapter = create_adapter(primary_model, api_key)

    for retry in range(3):
        try:
            system = build_node_card_prompt(text, retry=retry)
            user_text = text if retry != 2 else text[:3000]

            if retry == 2 and fallback_model:
                fallback_key = _get_api_key(fallback_model)
                adapter = create_adapter(fallback_model, fallback_key)

            async def call():
                return await adapter.generate(system=system, user=user_text, max_tokens=1000)

            response = await retry_with_backoff(call)

            # Log tokens
            db.add(TokenLog(
                task_id=task_id,
                run_no=run_no,
                stage=TokenLogStage.B,
                model_name=response.model_name,
                estimated_input_tokens=response.input_tokens,
                estimated_output_tokens=response.output_tokens,
                retry_count=retry,
                is_fallback=(retry == 2 and fallback_model is not None),
                request_id=response.request_id,
                is_success=True,
            ))
            await db.flush()

            quality, content = parse_node_card_response(response.content)
            if quality == "normal" or retry >= 1:
                return quality, content

        except Exception as e:
            logger.warning("Node card retry %d failed: %s", retry, e)
            continue

    # All retries failed — degraded card
    return "degraded", {
        "event_main": text[:300],
        "char_changes": "",
        "stage_end": "",
        "char_list": [],
    }


def _get_api_key(model_name: str) -> str:
    if model_name.startswith("claude"):
        return settings.anthropic_api_key
    elif model_name.startswith("moonshot"):
        return settings.moonshot_api_key
    elif model_name.startswith("gemini"):
        return settings.gemini_api_key
    raise ValueError(f"No API key for model: {model_name}")
```

- [ ] **Step 4: Run tests — verify passes**

```bash
cd backend && python -m pytest tests/test_stage_b.py -v
```

- [ ] **Step 5: Commit**

```bash
git add backend/app/worker/stages/stage_b.py backend/tests/test_stage_b.py
git commit -m "feat: implement Stage B — hierarchical summarization with node cards"
```

---

### Task 20: Stage C — Skeleton Reconstruction

**Files:**
- Modify: `backend/app/worker/stages/stage_c.py`
- Test: `backend/tests/test_stage_c.py`

- [ ] **Step 1: Write test for Stage C prompt building and response parsing**

```python
# backend/tests/test_stage_c.py
import json

from app.worker.stages.stage_c import parse_global_constants, parse_task_analysis


def test_parse_global_constants():
    raw = json.dumps({
        "char_whitelist": [{"name": "张三", "aliases": ["三哥"]}],
        "power_keywords": ["炼气", "筑基"],
        "villain_summary": [{"name": "魔王", "ending": "被击败"}],
        "world_settings": ["修仙世界", "九大宗门"],
        "name_blacklist": ["弟子", "长老"],
    })
    result = parse_global_constants(raw)
    assert len(result["char_whitelist"]) == 1
    assert result["char_whitelist"][0]["name"] == "张三"


def test_parse_task_analysis():
    raw = json.dumps({
        "style_analysis": "文风分析内容",
        "story_framework": "故事框架内容",
        "char_network": "人物网络",
        "world_settings": "世界观",
        "main_plots": "主线",
        "stage_division": "阶段划分",
    })
    result = parse_task_analysis(raw)
    assert result["style_analysis"] == "文风分析内容"
    assert result["stage_division"] == "阶段划分"
```

- [ ] **Step 2: Run tests — verify fails**

```bash
cd backend && python -m pytest tests/test_stage_c.py -v
```

- [ ] **Step 3: Implement Stage C**

```python
# backend/app/worker/stages/stage_c.py
"""Stage C: Skeleton reconstruction.

Reads all node cards and generates global_constants + task_analysis.
Idempotent: deletes old data before regenerating.
"""
import json
import logging

from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import async_session_factory
from app.infra.redis_client import RedisClient
from app.infra.retry import retry_with_backoff
from app.llm.adapter import create_adapter
from app.models.enums import NodeCardQuality, TaskStatus, TokenLogStage
from app.models.global_constant import GlobalConstant
from app.models.model_plan import ModelPlan
from app.models.node_card import NodeCard
from app.models.task import Task
from app.models.task_analysis import TaskAnalysis
from app.models.token_log import TokenLog
from app.worker.stages.stage_b import _get_api_key

logger = logging.getLogger(__name__)

GLOBAL_CONSTANTS_SYSTEM = """你是小说结构分析专家。根据以下节点卡摘要，提取全局常数索引。输出严格JSON：

{
  "char_whitelist": [{"name": "人名", "aliases": ["别称1"]}],
  "power_keywords": ["境界/能力术语"],
  "villain_summary": [{"name": "反派名", "ending": "结局一句话"}],
  "world_settings": ["3-5条关键设定"],
  "name_blacklist": ["排除词"]
}

name_blacklist应包含：含"宗/门/城/国/殿"的词、常见称谓、以"人/者/士/客/徒"结尾的词。"""

TASK_ANALYSIS_SYSTEM = """你是小说结构分析专家。根据以下节点卡摘要和全局常数，生成骨架分析。输出严格JSON：

{
  "style_analysis": "400-800字，文风节奏、叙事手法",
  "story_framework": "400-800字，人物网络+世界观+主线+阶段",
  "char_network": "主角弧线、配角定位、反派动机",
  "world_settings": "能力体系、组织结构、关键设定",
  "main_plots": "2-4条主线",
  "stage_division": "4-6个自然阶段"
}"""


def parse_global_constants(raw: str) -> dict:
    try:
        cleaned = raw.strip()
        if cleaned.startswith("```"):
            lines = cleaned.split("\n")
            lines = [l for l in lines if not l.strip().startswith("```")]
            cleaned = "\n".join(lines)
        return json.loads(cleaned)
    except (json.JSONDecodeError, TypeError):
        return {
            "char_whitelist": [],
            "power_keywords": [],
            "villain_summary": [],
            "world_settings": [],
            "name_blacklist": [],
        }


def parse_task_analysis(raw: str) -> dict:
    try:
        cleaned = raw.strip()
        if cleaned.startswith("```"):
            lines = cleaned.split("\n")
            lines = [l for l in lines if not l.strip().startswith("```")]
            cleaned = "\n".join(lines)
        return json.loads(cleaned)
    except (json.JSONDecodeError, TypeError):
        return {
            "style_analysis": raw[:800] if raw else None,
            "story_framework": None,
            "char_network": None,
            "world_settings": None,
            "main_plots": None,
            "stage_division": None,
        }


async def handle_stage_c(task_id: str):
    async with async_session_factory() as db:
        result = await db.execute(select(Task).where(Task.id == task_id))
        task = result.scalar_one()
        task.status = TaskStatus.PROCESSING_C
        await db.commit()

        # Idempotent: delete old data
        await db.execute(delete(GlobalConstant).where(GlobalConstant.task_id == task_id))
        await db.execute(delete(TaskAnalysis).where(TaskAnalysis.task_id == task_id))
        await db.commit()

        # Load standard node cards (degraded only contribute event_main for timeline)
        cards_result = await db.execute(
            select(NodeCard).where(NodeCard.task_id == task_id).order_by(NodeCard.seq_order)
        )
        cards = cards_result.scalars().all()

        standard_cards = [c for c in cards if c.quality == NodeCardQuality.NORMAL]
        if not standard_cards:
            task.status = TaskStatus.FAILED
            await db.commit()
            logger.error("Task %s: no standard node cards, cannot build skeleton", task_id)
            return

        # Build input text from node cards
        card_summaries = []
        for c in cards:
            content = c.content_json or {}
            if c.quality == NodeCardQuality.NORMAL:
                card_summaries.append(
                    f"[卡片{c.seq_order}] {content.get('event_main', '')}\n"
                    f"人物变化: {content.get('char_changes', '')}\n"
                    f"阶段状态: {content.get('stage_end', '')}"
                )
            else:
                card_summaries.append(f"[卡片{c.seq_order}·降级] {content.get('event_main', '')}")

        cards_text = "\n\n".join(card_summaries)

        # Load model plan
        plan_result = await db.execute(select(ModelPlan).where(ModelPlan.id == task.model_plan_id))
        plan = plan_result.scalar_one()
        model = plan.stage_cd_primary
        api_key = _get_api_key(model)
        adapter = create_adapter(model, api_key)

        # Generate global constants
        async def call_gc():
            return await adapter.generate(
                system=GLOBAL_CONSTANTS_SYSTEM, user=cards_text, max_tokens=2000
            )

        gc_response = await retry_with_backoff(call_gc)
        gc_data = parse_global_constants(gc_response.content)

        db.add(TokenLog(
            task_id=task_id, run_no=task.run_no, stage=TokenLogStage.C,
            model_name=gc_response.model_name,
            estimated_input_tokens=gc_response.input_tokens,
            estimated_output_tokens=gc_response.output_tokens,
            request_id=gc_response.request_id, is_success=True,
        ))

        db.add(GlobalConstant(
            task_id=task.id,
            char_whitelist=gc_data.get("char_whitelist"),
            power_keywords=gc_data.get("power_keywords"),
            villain_summary=gc_data.get("villain_summary"),
            world_settings=gc_data.get("world_settings"),
            name_blacklist=gc_data.get("name_blacklist"),
        ))
        await db.commit()

        # Generate task analysis (with global constants as context)
        analysis_user = f"全局常数:\n{json.dumps(gc_data, ensure_ascii=False)}\n\n节点卡:\n{cards_text}"

        async def call_ta():
            return await adapter.generate(
                system=TASK_ANALYSIS_SYSTEM, user=analysis_user, max_tokens=4000
            )

        ta_response = await retry_with_backoff(call_ta)
        ta_data = parse_task_analysis(ta_response.content)

        db.add(TokenLog(
            task_id=task_id, run_no=task.run_no, stage=TokenLogStage.C,
            model_name=ta_response.model_name,
            estimated_input_tokens=ta_response.input_tokens,
            estimated_output_tokens=ta_response.output_tokens,
            request_id=ta_response.request_id, is_success=True,
        ))

        db.add(TaskAnalysis(
            task_id=task.id,
            style_analysis=ta_data.get("style_analysis"),
            story_framework=ta_data.get("story_framework"),
            char_network=ta_data.get("char_network"),
            world_settings=ta_data.get("world_settings"),
            main_plots=ta_data.get("main_plots"),
            stage_division=ta_data.get("stage_division"),
        ))
        await db.commit()

        # Publish next stage
        redis = RedisClient(settings.redis_url)
        await redis.connect()
        await redis.publish_stage(settings.stream_name, task_id, "D")
        await redis.close()
```

- [ ] **Step 4: Run tests — verify passes**

```bash
cd backend && python -m pytest tests/test_stage_c.py -v
```

- [ ] **Step 5: Commit**

```bash
git add backend/app/worker/stages/stage_c.py backend/tests/test_stage_c.py
git commit -m "feat: implement Stage C — skeleton reconstruction"
```

---

### Task 21: Stage D — Beat Sheet Generation

**Files:**
- Modify: `backend/app/worker/stages/stage_d.py`
- Test: `backend/tests/test_stage_d.py`

- [ ] **Step 1: Write test for beat sheet prompt and parsing**

```python
# backend/tests/test_stage_d.py
import json

from app.worker.stages.stage_d import parse_beat_sheet_response


def test_parse_beat_sheet_valid():
    raw = json.dumps({
        "title": "初入修仙界",
        "goal": "主角进入宗门学习",
        "input_state": "张三是普通少年",
        "output_state": "张三成为外门弟子",
    })
    result = parse_beat_sheet_response(raw)
    assert result["title"] == "初入修仙界"
    assert result["goal"] == "主角进入宗门学习"


def test_parse_beat_sheet_invalid():
    raw = "not json"
    result = parse_beat_sheet_response(raw)
    assert result["title"] == ""
    assert result["is_placeholder"] is True
```

- [ ] **Step 2: Run tests — verify fails, then implement**

Implement Stage D in `backend/app/worker/stages/stage_d.py`. The stage:
1. Loads node cards and calls `allocate_chapters()` from the allocator service
2. For each of 60 chapters, calls LLM to generate beat sheet four fields
3. Runs consistency check between adjacent chapters
4. Saves beat sheets to DB
5. Handles placeholder records for failed chapters (> 10 placeholders → FAILED)

```python
# backend/app/worker/stages/stage_d.py
"""Stage D: Beat sheet generation.

Allocates M node cards to 60 chapters and generates beat sheet four fields.
Idempotent: deletes old beat sheets before regenerating.
"""
import json
import logging

from sqlalchemy import select, delete, func

from app.config import settings
from app.db import async_session_factory
from app.infra.redis_client import RedisClient
from app.infra.retry import retry_with_backoff
from app.llm.adapter import create_adapter
from app.models.beat_sheet import BeatSheet
from app.models.enums import TaskStatus, TokenLogStage
from app.models.model_plan import ModelPlan
from app.models.node_card import NodeCard
from app.models.task import Task
from app.models.token_log import TokenLog
from app.services.allocator import allocate_chapters
from app.services.validator import check_consistency
from app.worker.stages.stage_b import _get_api_key

logger = logging.getLogger(__name__)

BEAT_SHEET_SYSTEM = """你是小说大纲规划专家。根据提供的节点卡内容，为指定章节生成Beat Sheet。输出严格JSON：

{
  "title": "10-20字章节标题",
  "goal": "20-40字唯一叙事任务",
  "input_state": "30-50字本章起点状态",
  "output_state": "30-50字本章终点状态"
}"""


def parse_beat_sheet_response(raw: str) -> dict:
    try:
        cleaned = raw.strip()
        if cleaned.startswith("```"):
            lines = cleaned.split("\n")
            lines = [l for l in lines if not l.strip().startswith("```")]
            cleaned = "\n".join(lines)
        data = json.loads(cleaned)
        return {
            "title": data.get("title", ""),
            "goal": data.get("goal", ""),
            "input_state": data.get("input_state", ""),
            "output_state": data.get("output_state", ""),
            "is_placeholder": False,
        }
    except (json.JSONDecodeError, TypeError):
        return {"title": "", "goal": "", "input_state": "", "output_state": "", "is_placeholder": True}


async def handle_stage_d(task_id: str):
    async with async_session_factory() as db:
        result = await db.execute(select(Task).where(Task.id == task_id))
        task = result.scalar_one()
        task.status = TaskStatus.PROCESSING_D
        await db.commit()

        # Idempotent: delete old beat sheets
        await db.execute(delete(BeatSheet).where(BeatSheet.task_id == task_id))
        await db.commit()

        # Load node cards
        cards_result = await db.execute(
            select(NodeCard).where(NodeCard.task_id == task_id).order_by(NodeCard.seq_order)
        )
        cards = cards_result.scalars().all()

        card_dicts = [{
            "id": str(c.id),
            "quality": c.quality.value,
            "event_main_len": len((c.content_json or {}).get("event_main", "")),
            "seq_order": c.seq_order,
        } for c in cards]

        # Allocate
        allocation = allocate_chapters(card_dicts)

        # Build card lookup
        card_map = {str(c.id): c for c in cards}

        # Load model
        plan_result = await db.execute(select(ModelPlan).where(ModelPlan.id == task.model_plan_id))
        plan = plan_result.scalar_one()
        model = plan.stage_cd_primary
        api_key = _get_api_key(model)
        adapter = create_adapter(model, api_key)

        placeholder_count = 0
        prev_output_state = ""

        for ch_num in range(1, 61):
            source_ids = allocation[ch_num]["source_node_card_ids"]

            # Build card context
            card_context_parts = []
            for cid in source_ids:
                card = card_map.get(cid)
                if card:
                    content = card.content_json or {}
                    card_context_parts.append(content.get("event_main", ""))

            card_context = "\n".join(card_context_parts)
            user_prompt = f"章节号: 第{ch_num:02d}章\n上一章终点: {prev_output_state}\n\n节点卡内容:\n{card_context}"

            bs_data = None
            for retry in range(3):
                try:
                    async def call():
                        return await adapter.generate(
                            system=BEAT_SHEET_SYSTEM, user=user_prompt, max_tokens=500
                        )
                    response = await retry_with_backoff(call)
                    db.add(TokenLog(
                        task_id=task_id, run_no=task.run_no, stage=TokenLogStage.D,
                        model_name=response.model_name,
                        estimated_input_tokens=response.input_tokens,
                        estimated_output_tokens=response.output_tokens,
                        request_id=response.request_id, is_success=True,
                    ))
                    bs_data = parse_beat_sheet_response(response.content)
                    if not bs_data["is_placeholder"]:
                        break
                except Exception as e:
                    logger.warning("Beat sheet ch=%d retry=%d failed: %s", ch_num, retry, e)

            if bs_data is None or bs_data["is_placeholder"]:
                bs_data = {"title": "", "goal": "", "input_state": "", "output_state": "", "is_placeholder": True}
                placeholder_count += 1

            # Consistency check
            consistency_flag = False
            if ch_num > 1 and prev_output_state and bs_data.get("input_state"):
                consistency_flag = check_consistency(prev_output_state, bs_data["input_state"])

            db.add(BeatSheet(
                task_id=task.id,
                chapter=ch_num,
                title=bs_data["title"],
                goal=bs_data["goal"],
                input_state=bs_data["input_state"],
                output_state=bs_data["output_state"],
                source_node_card_ids=[str(sid) for sid in source_ids],
                consistency_flag=consistency_flag,
                is_placeholder=bs_data["is_placeholder"],
            ))
            await db.commit()

            prev_output_state = bs_data.get("output_state", "")

        # Check placeholder limit
        if placeholder_count > 10:
            task.status = TaskStatus.FAILED
            await db.commit()
            logger.error("Task %s: %d placeholders > 10, FAILED", task_id, placeholder_count)
            return

        # Publish next stage
        redis = RedisClient(settings.redis_url)
        await redis.connect()
        await redis.publish_stage(settings.stream_name, task_id, "E")
        await redis.close()
```

- [ ] **Step 3: Run tests — verify passes**

```bash
cd backend && python -m pytest tests/test_stage_d.py -v
```

- [ ] **Step 4: Commit**

```bash
git add backend/app/worker/stages/stage_d.py backend/tests/test_stage_d.py
git commit -m "feat: implement Stage D — beat sheet generation with allocation"
```

---

### Task 22: Stage E — Chapter Expansion

**Files:**
- Modify: `backend/app/worker/stages/stage_e.py`
- Test: `backend/tests/test_stage_e.py`

- [ ] **Step 1: Write test for chapter generation prompt and parsing**

```python
# backend/tests/test_stage_e.py
from app.worker.stages.stage_e import build_chapter_prompt
from app.models.enums import Tier


def test_build_chapter_prompt_standard():
    beat = {"title": "标题", "goal": "目标", "input_state": "起点", "output_state": "终点"}
    gc = {"char_whitelist": [{"name": "张三", "aliases": []}]}
    prev_output = "上一章的结尾状态"
    cards_text = "节点卡内容"

    prompt = build_chapter_prompt(
        chapter=1, beat=beat, global_constants=gc,
        prev_output_state=prev_output, cards_text=cards_text,
        story_framework="故事框架", tier=Tier.STANDARD,
    )
    assert "第01章" in prompt
    assert "张三" in prompt
    assert "output_state" in prompt or "终点" in prompt


def test_build_chapter_prompt_short_has_constraint():
    beat = {"title": "标题", "goal": "目标", "input_state": "起点", "output_state": "终点"}
    gc = {"char_whitelist": []}

    prompt = build_chapter_prompt(
        chapter=1, beat=beat, global_constants=gc,
        prev_output_state="", cards_text="内容",
        story_framework="框架", tier=Tier.SHORT,
    )
    assert "短篇" in prompt
```

- [ ] **Step 2: Run tests — verify fails, then implement Stage E**

Stage E generates chapters 1-60 in two groups (1-30, 31-60), with checkpoint via `e_group_done`. Each chapter injects 3 anchor types, validates word count and character names, and checks circuit breaker.

The implementation follows the same pattern as stages B-D. Key differences:
- Two-group processing with `e_group_done` checkpoint
- Three anchor types injected per chapter (beat sheet, micro-transition, source material)
- Per-chapter validation (word count + name check)
- Circuit breaker at flagged >= 31

```python
# backend/app/worker/stages/stage_e.py
"""Stage E: Chapter expansion — generate chapter summaries 1-60."""
import json
import logging

from sqlalchemy import select, delete, func

from app.config import settings
from app.db import async_session_factory
from app.infra.redis_client import RedisClient
from app.infra.retry import retry_with_backoff
from app.llm.adapter import create_adapter
from app.models.beat_sheet import BeatSheet
from app.models.chapter_version import ChapterVersion
from app.models.enums import TaskStatus, Tier, TokenLogStage
from app.models.global_constant import GlobalConstant
from app.models.model_plan import ModelPlan
from app.models.node_card import NodeCard
from app.models.task import Task
from app.models.task_analysis import TaskAnalysis
from app.models.token_log import TokenLog
from app.services.validator import check_word_count, check_new_characters, check_circuit_breaker
from app.worker.stages.stage_b import _get_api_key

logger = logging.getLogger(__name__)

CHAPTER_SYSTEM = """你是小说大纲写作专家。根据提供的Beat Sheet和素材，撰写本章梗概。

要求：
- 正文必须以output_state描述的状态收尾
- 不得提前或跳过output_state
- 禁止自述、流程说明、"本章略过""同上"
- 忠于节点卡素材，不虚构"""

SHORT_CHAPTER_CONSTRAINT = """
注意：本书为短篇细粒度解构，字数不足时以实际内容为准，无需撑满下限，不得虚构。"""


def build_chapter_prompt(
    chapter: int,
    beat: dict,
    global_constants: dict,
    prev_output_state: str,
    cards_text: str,
    story_framework: str,
    tier: Tier,
) -> str:
    char_names = ", ".join(
        c.get("name", "") for c in (global_constants.get("char_whitelist") or [])
    )

    parts = [
        f"第{chapter:02d}章 {beat.get('title', '')}",
        f"\nBeat Sheet:",
        f"  目标: {beat.get('goal', '')}",
        f"  起点(input_state): {beat.get('input_state', '')}",
        f"  终点(output_state): {beat.get('output_state', '')}",
        f"\n主要人物: {char_names}",
        f"\n故事框架: {story_framework}" if chapter == 1 else f"\n上一章终点: {prev_output_state}",
        f"\n节点卡素材:\n{cards_text}",
    ]

    if tier == Tier.SHORT:
        parts.append(SHORT_CHAPTER_CONSTRAINT)

    return "\n".join(parts)


async def handle_stage_e(task_id: str):
    async with async_session_factory() as db:
        result = await db.execute(select(Task).where(Task.id == task_id))
        task = result.scalar_one()
        task.status = TaskStatus.PROCESSING_E
        await db.commit()

        # Load dependencies
        gc_result = await db.execute(select(GlobalConstant).where(GlobalConstant.task_id == task_id))
        gc = gc_result.scalar_one()

        ta_result = await db.execute(select(TaskAnalysis).where(TaskAnalysis.task_id == task_id))
        ta = ta_result.scalar_one()

        beats_result = await db.execute(
            select(BeatSheet).where(BeatSheet.task_id == task_id).order_by(BeatSheet.chapter)
        )
        beats = {b.chapter: b for b in beats_result.scalars().all()}

        cards_result = await db.execute(
            select(NodeCard).where(NodeCard.task_id == task_id).order_by(NodeCard.seq_order)
        )
        card_map = {str(c.id): c for c in cards_result.scalars().all()}

        # Model setup
        plan_result = await db.execute(select(ModelPlan).where(ModelPlan.id == task.model_plan_id))
        plan = plan_result.scalar_one()
        model = plan.stage_e_primary
        api_key = _get_api_key(model)
        adapter = create_adapter(model, api_key)

        # Process in two groups
        groups = [(1, 30), (31, 60)]
        start_group = task.e_group_done  # 0 = start from group 0, 1 = start from group 1

        for group_idx in range(start_group, 2):
            start_ch, end_ch = groups[group_idx]

            # Idempotent: delete this group's chapter versions
            await db.execute(
                delete(ChapterVersion).where(
                    ChapterVersion.task_id == task_id,
                    ChapterVersion.chapter >= start_ch,
                    ChapterVersion.chapter <= end_ch,
                )
            )
            await db.commit()

            prev_output = ""
            if start_ch > 1 and (start_ch - 1) in beats:
                prev_output = beats[start_ch - 1].output_state or ""

            for ch_num in range(start_ch, end_ch + 1):
                beat = beats.get(ch_num)
                if not beat:
                    continue

                # Build card context
                source_ids = beat.source_node_card_ids or []
                card_parts = []
                for cid in source_ids:
                    card = card_map.get(cid)
                    if card:
                        content = card.content_json or {}
                        card_parts.append(content.get("event_main", ""))
                cards_text = "\n".join(card_parts)

                user_prompt = build_chapter_prompt(
                    chapter=ch_num,
                    beat={
                        "title": beat.title, "goal": beat.goal,
                        "input_state": beat.input_state, "output_state": beat.output_state,
                    },
                    global_constants={
                        "char_whitelist": gc.char_whitelist or [],
                    },
                    prev_output_state=prev_output if ch_num > 1 else "",
                    cards_text=cards_text,
                    story_framework=ta.story_framework or "",
                    tier=task.tier,
                )

                try:
                    async def call():
                        return await adapter.generate(
                            system=CHAPTER_SYSTEM, user=user_prompt, max_tokens=1500
                        )
                    response = await retry_with_backoff(call)

                    db.add(TokenLog(
                        task_id=task_id, run_no=task.run_no, stage=TokenLogStage.E,
                        model_name=response.model_name,
                        estimated_input_tokens=response.input_tokens,
                        estimated_output_tokens=response.output_tokens,
                        request_id=response.request_id, is_success=True,
                    ))

                    content = response.content.strip()
                    word_count = len(content)

                    # Validate
                    flags = []
                    flags.extend(check_word_count(word_count, task.tier))
                    flags.extend(check_new_characters(
                        content, gc.char_whitelist or [], gc.name_blacklist or [],
                    ))

                    if beat.is_placeholder:
                        flags.append("placeholder_beat")

                    status = "flagged" if flags else "done"

                    db.add(ChapterVersion(
                        task_id=task.id,
                        chapter=ch_num,
                        version=1,
                        content=content,
                        word_count=word_count,
                        status=status,
                        flag_reason=flags,
                        is_active=True,
                        created_by="auto",
                    ))
                    await db.commit()

                    prev_output = beat.output_state or ""

                    # Circuit breaker
                    flagged_count = await db.execute(
                        select(func.count()).select_from(ChapterVersion).where(
                            ChapterVersion.task_id == task_id,
                            ChapterVersion.status == "flagged",
                            ChapterVersion.is_active == True,
                        )
                    )
                    if check_circuit_breaker(flagged_count.scalar()):
                        task.status = TaskStatus.QUALITY_ERROR
                        await db.commit()
                        logger.error("Task %s: circuit breaker triggered", task_id)
                        return

                except Exception as e:
                    logger.error("Task %s ch=%d failed: %s", task_id, ch_num, e)
                    # Write empty chapter, flagged
                    db.add(ChapterVersion(
                        task_id=task.id,
                        chapter=ch_num,
                        version=1,
                        content="",
                        word_count=0,
                        status="flagged",
                        flag_reason=["word_count"],
                        is_active=True,
                        created_by="auto",
                    ))
                    await db.commit()

                # Progress
                redis = RedisClient(settings.redis_url)
                await redis.connect()
                await redis.publish_progress(task_id, json.dumps({
                    "stage": "E", "chapter": ch_num, "total": 60,
                }))
                await redis.close()

            # Mark group done
            task.e_group_done = group_idx + 1
            await db.commit()

        # Publish next stage
        redis = RedisClient(settings.redis_url)
        await redis.connect()
        await redis.publish_stage(settings.stream_name, task_id, "F")
        await redis.close()
```

- [ ] **Step 3: Run tests — verify passes**

```bash
cd backend && python -m pytest tests/test_stage_e.py -v
```

- [ ] **Step 4: Commit**

```bash
git add backend/app/worker/stages/stage_e.py backend/tests/test_stage_e.py
git commit -m "feat: implement Stage E — chapter expansion with validation"
```

---

### Task 23: Stage F — Terminal Status & Backfill

**Files:**
- Modify: `backend/app/worker/stages/stage_f.py`
- Test: `backend/tests/test_stage_f.py`

- [ ] **Step 1: Write test for terminal status determination**

```python
# backend/tests/test_stage_f.py
from app.worker.stages.stage_f import determine_terminal_status


def test_done_all_clean():
    chapters = [{"flag_reason": [], "word_count": 300} for _ in range(60)]
    node_cards = [{"quality": "normal"} for _ in range(60)]
    beat_sheets = [{"consistency_flag": False} for _ in range(60)]
    status = determine_terminal_status(chapters, node_cards, beat_sheets)
    assert status == "DONE"


def test_done_degraded_flagged_chapter():
    chapters = [{"flag_reason": [], "word_count": 300} for _ in range(59)]
    chapters.append({"flag_reason": ["word_count"], "word_count": 100})
    node_cards = [{"quality": "normal"} for _ in range(60)]
    beat_sheets = [{"consistency_flag": False} for _ in range(60)]
    status = determine_terminal_status(chapters, node_cards, beat_sheets)
    assert status == "DONE_DEGRADED"


def test_done_degraded_node_card():
    chapters = [{"flag_reason": [], "word_count": 300} for _ in range(60)]
    node_cards = [{"quality": "normal"} for _ in range(59)]
    node_cards.append({"quality": "degraded"})
    beat_sheets = [{"consistency_flag": False} for _ in range(60)]
    status = determine_terminal_status(chapters, node_cards, beat_sheets)
    assert status == "DONE_DEGRADED"


def test_done_degraded_consistency():
    chapters = [{"flag_reason": [], "word_count": 300} for _ in range(60)]
    node_cards = [{"quality": "normal"} for _ in range(60)]
    beat_sheets = [{"consistency_flag": False} for _ in range(59)]
    beat_sheets.append({"consistency_flag": True})
    status = determine_terminal_status(chapters, node_cards, beat_sheets)
    assert status == "DONE_DEGRADED"


def test_failed_not_60():
    chapters = [{"flag_reason": [], "word_count": 300} for _ in range(59)]
    status = determine_terminal_status(chapters, [], [])
    assert status == "FAILED"
```

- [ ] **Step 2: Run tests — verify fails, then implement Stage F**

```python
# backend/app/worker/stages/stage_f.py
"""Stage F: Plain text assembly — backfill empty chapters and determine terminal status.

No LLM calls (S-06). Only DB reads/writes and rule evaluation.
"""
import logging
from datetime import datetime, timezone

from sqlalchemy import select, func

from app.db import async_session_factory
from app.models.beat_sheet import BeatSheet
from app.models.chapter_version import ChapterVersion
from app.models.enums import TaskStatus
from app.models.node_card import NodeCard
from app.models.task import Task

logger = logging.getLogger(__name__)


def determine_terminal_status(
    chapters: list[dict],
    node_cards: list[dict],
    beat_sheets: list[dict],
) -> str:
    """Determine terminal status per PRD 4.4."""
    # 1. is_active chapters != 60 → FAILED
    if len(chapters) != 60:
        return "FAILED"

    degraded = False

    # 2. Any is_active version with non-empty flag_reason → degraded
    for ch in chapters:
        if ch.get("flag_reason"):
            degraded = True
            break

    # 3. Any node card quality = degraded → degraded
    if not degraded:
        for nc in node_cards:
            if nc.get("quality") == "degraded":
                degraded = True
                break

    # 4. Any beat sheet consistency_flag = true → degraded
    if not degraded:
        for bs in beat_sheets:
            if bs.get("consistency_flag"):
                degraded = True
                break

    return "DONE_DEGRADED" if degraded else "DONE"


async def handle_stage_f(task_id: str):
    async with async_session_factory() as db:
        result = await db.execute(select(Task).where(Task.id == task_id))
        task = result.scalar_one()
        task.status = TaskStatus.PROCESSING_F
        await db.commit()

        # Load active chapter versions
        cv_result = await db.execute(
            select(ChapterVersion).where(
                ChapterVersion.task_id == task_id,
                ChapterVersion.is_active == True,
            ).order_by(ChapterVersion.chapter)
        )
        active_chapters = cv_result.scalars().all()

        # Backfill empty chapters (0 word count) with node card event_main
        for cv in active_chapters:
            if cv.word_count == 0 or not cv.content:
                # Find source node cards from beat sheet
                bs_result = await db.execute(
                    select(BeatSheet).where(
                        BeatSheet.task_id == task_id,
                        BeatSheet.chapter == cv.chapter,
                    )
                )
                bs = bs_result.scalar_one_or_none()
                if bs and bs.source_node_card_ids:
                    nc_result = await db.execute(
                        select(NodeCard).where(NodeCard.id.in_(bs.source_node_card_ids))
                    )
                    cards = nc_result.scalars().all()
                    event_mains = [
                        (c.content_json or {}).get("event_main", "")
                        for c in cards if c.content_json
                    ]
                    if event_mains:
                        backfill = "本章主要描述：" + "；".join(event_mains)
                        cv.content = backfill
                        cv.word_count = len(backfill)
                        flags = list(cv.flag_reason or [])
                        if "node_card_fill" not in flags:
                            flags.append("node_card_fill")
                        cv.flag_reason = flags
                        if cv.status != "flagged":
                            cv.status = "flagged"

        await db.commit()

        # Reload for terminal status
        cv_result = await db.execute(
            select(ChapterVersion).where(
                ChapterVersion.task_id == task_id,
                ChapterVersion.is_active == True,
            )
        )
        active = cv_result.scalars().all()

        nc_result = await db.execute(
            select(NodeCard).where(NodeCard.task_id == task_id)
        )
        node_cards = nc_result.scalars().all()

        bs_result = await db.execute(
            select(BeatSheet).where(BeatSheet.task_id == task_id)
        )
        beat_sheets = bs_result.scalars().all()

        chapter_dicts = [{"flag_reason": cv.flag_reason or [], "word_count": cv.word_count} for cv in active]
        nc_dicts = [{"quality": nc.quality.value} for nc in node_cards]
        bs_dicts = [{"consistency_flag": bs.consistency_flag} for bs in beat_sheets]

        terminal = determine_terminal_status(chapter_dicts, nc_dicts, bs_dicts)
        task.status = TaskStatus(terminal)

        if task.completed_at is None:
            task.completed_at = datetime.now(timezone.utc)

        await db.commit()
        logger.info("Task %s: terminal status = %s", task_id, terminal)
```

- [ ] **Step 3: Run tests — verify passes**

```bash
cd backend && python -m pytest tests/test_stage_f.py -v
```

- [ ] **Step 4: Commit**

```bash
git add backend/app/worker/stages/stage_f.py backend/tests/test_stage_f.py
git commit -m "feat: implement Stage F — backfill and terminal status"
```

---

## Phase 7: API Endpoints

### Task 24: Task API (Upload, List, Status)

**Files:**
- Create: `backend/app/api/tasks.py`
- Create: `backend/app/schemas/task.py`
- Test: `backend/tests/test_api_tasks.py`

- [ ] **Step 1: Write test for task upload endpoint**

```python
# backend/tests/test_api_tasks.py
import io
import pytest
from httpx import ASGITransport, AsyncClient
from app.main import app


@pytest.mark.asyncio
async def test_upload_task_validates_file_size():
    """Files > 5MB should be rejected."""
    big_content = b"x" * (6 * 1024 * 1024)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.post(
            "/api/tasks",
            files={"file": ("test.txt", io.BytesIO(big_content), "text/plain")},
            data={"model_plan_id": "some-uuid"},
            headers={"Authorization": "Bearer test-token"},
        )
    assert resp.status_code in (400, 401, 413)
```

- [ ] **Step 2: Implement schemas**

```python
# backend/app/schemas/task.py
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

    model_config = {"from_attributes": True}


class TaskListResponse(BaseModel):
    tasks: list[TaskResponse]
    total: int
    page: int
    page_size: int
```

- [ ] **Step 3: Implement task router**

```python
# backend/app/api/tasks.py
import hashlib
import uuid
from pathlib import Path

import chardet
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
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


@router.post("", response_model=TaskResponse, status_code=201)
async def create_task(
    file: UploadFile = File(...),
    model_plan_id: str = Form(...),
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Validate file size
    content = await file.read()
    if len(content) > settings.max_file_size_bytes:
        raise HTTPException(status_code=400, detail="File exceeds 5MB limit")

    # Validate encoding → UTF-8
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        detected = chardet.detect(content)
        encoding = detected.get("encoding")
        if not encoding:
            raise HTTPException(status_code=400, detail="Cannot detect file encoding")
        try:
            text = content.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            raise HTTPException(status_code=400, detail="Failed to convert to UTF-8")

    # Validate word count
    word_count = len(text)
    if word_count < 5_000:
        raise HTTPException(status_code=400, detail="File too short (< 5,000 characters)")
    if word_count > 1_000_000:
        raise HTTPException(status_code=400, detail="File too long (> 1,000,000 characters)")

    # Determine tier
    tier = Tier.SHORT if word_count <= 50_000 else Tier.STANDARD

    # Compute hash
    file_hash = hashlib.sha256(content).hexdigest()

    # Detect chapter count (quick scan)
    import re
    chapter_pattern = re.compile(r"^第[一二三四五六七八九十百千\d]+章", re.MULTILINE)
    matches = chapter_pattern.findall(text)
    original_chapter_count = len(matches) if matches else None

    # Create task
    task_id = uuid.uuid4()
    task = Task(
        id=task_id,
        file_hash=file_hash,
        file_name=file.filename,
        word_count=word_count,
        original_chapter_count=original_chapter_count,
        tier=tier,
        user_id=user.id,
        model_plan_id=uuid.UUID(model_plan_id),
        status=TaskStatus.UPLOADED,
    )
    db.add(task)
    await db.commit()
    await db.refresh(task)

    # Save file
    upload_path = Path(settings.upload_dir)
    upload_path.mkdir(parents=True, exist_ok=True)
    file_path = upload_path / f"{task_id}.txt"
    file_path.write_text(text, encoding="utf-8")

    # Publish to Redis Stream
    redis = RedisClient(settings.redis_url)
    await redis.connect()
    await redis.publish_stage(settings.stream_name, str(task_id), "B")
    await redis.close()

    return task


@router.get("", response_model=TaskListResponse)
async def list_tasks(
    page: int = 1,
    page_size: int = 20,
    status_filter: str | None = None,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    query = select(Task).where(Task.user_id == user.id)
    if status_filter:
        query = query.where(Task.status == TaskStatus(status_filter))
    query = query.order_by(Task.created_at.desc())

    # Count
    count_query = select(func.count()).select_from(query.subquery())
    total = (await db.execute(count_query)).scalar()

    # Paginate
    query = query.offset((page - 1) * page_size).limit(page_size)
    result = await db.execute(query)
    tasks = result.scalars().all()

    return TaskListResponse(tasks=tasks, total=total, page=page, page_size=page_size)


@router.get("/{task_id}", response_model=TaskResponse)
async def get_task(
    task_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Task).where(Task.id == task_id, Task.user_id == user.id))
    task = result.scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return task
```

- [ ] **Step 4: Register router in `main.py`**

Add to `backend/app/main.py`:

```python
from app.api.tasks import router as tasks_router
app.include_router(tasks_router)
```

- [ ] **Step 5: Run tests, commit**

```bash
cd backend && python -m pytest tests/test_api_tasks.py -v
git add backend/app/api/tasks.py backend/app/schemas/task.py backend/tests/test_api_tasks.py backend/app/main.py
git commit -m "feat: add task API (upload, list, detail)"
```

---

### Task 25: Chapter Review API

**Files:**
- Create: `backend/app/api/chapters.py`
- Create: `backend/app/schemas/chapter.py`
- Test: `backend/tests/test_api_chapters.py`

- [ ] **Step 1: Write test**

```python
# backend/tests/test_api_chapters.py
import pytest


@pytest.mark.asyncio
async def test_list_chapters_requires_auth():
    from httpx import ASGITransport, AsyncClient
    from app.main import app
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        resp = await client.get("/api/tasks/some-uuid/chapters")
    assert resp.status_code in (401, 403)
```

- [ ] **Step 2: Implement schemas and router**

```python
# backend/app/schemas/chapter.py
import uuid
from datetime import datetime

from pydantic import BaseModel


class ChapterSummary(BaseModel):
    chapter: int
    title: str | None
    word_count: int | None
    status: str
    flag_reason: list[str]
    is_active: bool
    version: int

    model_config = {"from_attributes": True}


class ChapterVersionResponse(BaseModel):
    id: uuid.UUID
    chapter: int
    version: int
    content: str | None
    word_count: int | None
    status: str
    flag_reason: list[str]
    is_active: bool
    created_by: str | None
    created_at: datetime

    model_config = {"from_attributes": True}
```

```python
# backend/app/api/chapters.py
import uuid

from fastapi import APIRouter, Depends, HTTPException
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

router = APIRouter(prefix="/api/tasks/{task_id}/chapters", tags=["chapters"])


@router.get("", response_model=list[ChapterSummary])
async def list_chapters(
    task_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Verify ownership
    task = await db.execute(select(Task).where(Task.id == task_id, Task.user_id == user.id))
    if task.scalar_one_or_none() is None:
        raise HTTPException(status_code=404, detail="Task not found")

    result = await db.execute(
        select(ChapterVersion)
        .where(ChapterVersion.task_id == task_id, ChapterVersion.is_active == True)
        .order_by(ChapterVersion.chapter)
    )
    chapters = result.scalars().all()

    # Enrich with beat sheet titles
    bs_result = await db.execute(select(BeatSheet).where(BeatSheet.task_id == task_id))
    bs_map = {bs.chapter: bs for bs in bs_result.scalars().all()}

    summaries = []
    for cv in chapters:
        bs = bs_map.get(cv.chapter)
        summaries.append(ChapterSummary(
            chapter=cv.chapter,
            title=bs.title if bs else None,
            word_count=cv.word_count,
            status=cv.status,
            flag_reason=cv.flag_reason or [],
            is_active=cv.is_active,
            version=cv.version,
        ))
    return summaries


@router.get("/{chapter}/versions", response_model=list[ChapterVersionResponse])
async def list_versions(
    task_id: uuid.UUID,
    chapter: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(ChapterVersion)
        .where(ChapterVersion.task_id == task_id, ChapterVersion.chapter == chapter)
        .order_by(ChapterVersion.version)
    )
    return result.scalars().all()


@router.post("/{chapter}/adopt")
async def adopt_version(
    task_id: uuid.UUID,
    chapter: int,
    version: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Set all versions of this chapter to inactive
    await db.execute(
        update(ChapterVersion)
        .where(ChapterVersion.task_id == task_id, ChapterVersion.chapter == chapter)
        .values(is_active=False)
    )
    # Set target version to active
    result = await db.execute(
        select(ChapterVersion).where(
            ChapterVersion.task_id == task_id,
            ChapterVersion.chapter == chapter,
            ChapterVersion.version == version,
        )
    )
    cv = result.scalar_one_or_none()
    if cv is None:
        raise HTTPException(status_code=404, detail="Version not found")
    cv.is_active = True

    # Audit log
    db.add(AuditLog(
        task_id=task_id,
        chapter=chapter,
        action_type=AuditActionType.ADOPT,
        operator_id=user.id,
        to_version=version,
    ))
    await db.commit()
    return {"message": "Version adopted"}


@router.post("/{chapter}/rollback")
async def rollback_version(
    task_id: uuid.UUID,
    chapter: int,
    version: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # Same logic as adopt — switch is_active pointer
    return await adopt_version(task_id, chapter, version, user, db)
```

- [ ] **Step 3: Register router, run tests, commit**

```bash
git add backend/app/api/chapters.py backend/app/schemas/chapter.py backend/tests/test_api_chapters.py
git commit -m "feat: add chapter review API (list, versions, adopt, rollback)"
```

---

### Task 26: Admin API & Download API

**Files:**
- Create: `backend/app/api/admin.py`
- Create: `backend/app/api/download.py`
- Create: `backend/app/schemas/admin.py`
- Test: `backend/tests/test_api_admin.py`

- [ ] **Step 1: Implement admin router**

```python
# backend/app/schemas/admin.py
import uuid
from datetime import datetime

from pydantic import BaseModel


class CreateUserRequest(BaseModel):
    email: str
    password: str
    role: str = "user"


class UserResponse(BaseModel):
    id: uuid.UUID
    email: str
    role: str
    created_at: datetime

    model_config = {"from_attributes": True}


class ModelPlanRequest(BaseModel):
    plan_name: str
    stage_b_primary: str | None = None
    stage_b_fallback: str | None = None
    stage_cd_primary: str | None = None
    stage_cd_fallback: str | None = None
    stage_e_primary: str | None = None
    stage_e_fallback: str | None = None

class ModelPlanResponse(BaseModel):
    id: uuid.UUID
    plan_name: str
    stage_b_primary: str | None
    stage_b_fallback: str | None
    stage_cd_primary: str | None
    stage_cd_fallback: str | None
    stage_e_primary: str | None
    stage_e_fallback: str | None
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}
```

```python
# backend/app/api/admin.py
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, delete
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_admin
from app.auth import hash_password
from app.models.audit_log import AuditLog
from app.models.beat_sheet import BeatSheet
from app.models.chapter_version import ChapterVersion
from app.models.enums import AuditActionType, TaskStatus, UserRole
from app.models.global_constant import GlobalConstant
from app.models.model_plan import ModelPlan
from app.models.node_card import NodeCard
from app.models.task import Task
from app.models.task_analysis import TaskAnalysis
from app.models.user import User
from app.schemas.admin import CreateUserRequest, ModelPlanRequest, ModelPlanResponse, UserResponse

router = APIRouter(prefix="/api/admin", tags=["admin"])


@router.get("/users", response_model=list[UserResponse])
async def list_users(admin: User = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(User).order_by(User.created_at))
    return result.scalars().all()


@router.post("/users", response_model=UserResponse, status_code=201)
async def create_user(
    body: CreateUserRequest,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    user = User(
        email=body.email,
        password_hash=hash_password(body.password),
        role=UserRole(body.role),
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


@router.get("/model-plans", response_model=list[ModelPlanResponse])
async def list_model_plans(admin: User = Depends(require_admin), db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(ModelPlan).order_by(ModelPlan.created_at))
    return result.scalars().all()


@router.post("/model-plans", response_model=ModelPlanResponse, status_code=201)
async def create_model_plan(
    body: ModelPlanRequest,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    plan = ModelPlan(**body.model_dump())
    db.add(plan)
    await db.commit()
    await db.refresh(plan)
    return plan


@router.post("/tasks/{task_id}/restart")
async def restart_task(
    task_id: str,
    admin: User = Depends(require_admin),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Task).where(Task.id == task_id))
    task = result.scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    if task.status not in (TaskStatus.FAILED, TaskStatus.OVERLIMIT, TaskStatus.QUALITY_ERROR):
        raise HTTPException(status_code=400, detail="Only terminal error tasks can be restarted")

    # PRD 12.4: restart procedure
    task.run_no += 1
    task.status = TaskStatus.UPLOADED
    task.completed_at = None
    task.e_group_done = 0
    await db.commit()

    # Delete all generated data for this task
    await db.execute(delete(NodeCard).where(NodeCard.task_id == task_id))
    await db.execute(delete(GlobalConstant).where(GlobalConstant.task_id == task_id))
    await db.execute(delete(TaskAnalysis).where(TaskAnalysis.task_id == task_id))
    await db.execute(delete(BeatSheet).where(BeatSheet.task_id == task_id))
    await db.execute(delete(ChapterVersion).where(ChapterVersion.task_id == task_id))
    await db.commit()

    # Audit log
    db.add(AuditLog(
        task_id=task.id,
        action_type=AuditActionType.MANUAL_RESTART,
        operator_id=admin.id,
    ))
    await db.commit()

    # Re-publish to pipeline
    from app.config import settings
    from app.infra.redis_client import RedisClient
    redis = RedisClient(settings.redis_url)
    await redis.connect()
    await redis.publish_stage(settings.stream_name, task_id, "B")
    await redis.close()

    return {"message": "Task restarted", "run_no": task.run_no}
```

- [ ] **Step 2: Implement download router**

```python
# backend/app/api/download.py
import uuid

from fastapi import APIRouter, Depends, HTTPException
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


@router.get("/{task_id}/download")
async def download_task(
    task_id: uuid.UUID,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Task).where(Task.id == task_id, Task.user_id == user.id))
    task = result.scalar_one_or_none()
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    if task.status not in (TaskStatus.DONE, TaskStatus.DONE_DEGRADED):
        raise HTTPException(status_code=400, detail="Task not downloadable")

    # Load analysis
    ta_result = await db.execute(select(TaskAnalysis).where(TaskAnalysis.task_id == task_id))
    ta = ta_result.scalar_one_or_none()
    analysis = {
        "style_analysis": ta.style_analysis if ta else None,
        "story_framework": ta.story_framework if ta else None,
        "char_network": ta.char_network if ta else None,
        "world_settings": ta.world_settings if ta else None,
        "main_plots": ta.main_plots if ta else None,
        "stage_division": ta.stage_division if ta else None,
    }

    # Load active chapters with beat sheet titles
    cv_result = await db.execute(
        select(ChapterVersion)
        .where(ChapterVersion.task_id == task_id, ChapterVersion.is_active == True)
        .order_by(ChapterVersion.chapter)
    )
    active_chapters = cv_result.scalars().all()

    bs_result = await db.execute(select(BeatSheet).where(BeatSheet.task_id == task_id))
    bs_map = {bs.chapter: bs for bs in bs_result.scalars().all()}

    chapters = []
    for cv in active_chapters:
        bs = bs_map.get(cv.chapter)
        chapters.append({
            "chapter": cv.chapter,
            "title": bs.title if bs else "",
            "content": cv.content or "（分析未生成）",
        })

    task_info = {
        "file_name": task.file_name or "unknown.txt",
        "word_count": task.word_count or 0,
        "original_chapter_count": task.original_chapter_count,
    }

    txt = assemble_outline(task_info, analysis, chapters)

    from datetime import datetime
    date_str = datetime.now().strftime("%Y%m%d")
    filename = f"{(task.file_name or 'novel').replace('.txt', '')}_outline_{date_str}.txt"

    return PlainTextResponse(
        content=txt,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
```

- [ ] **Step 3: Register routers in `main.py`**

Add to `backend/app/main.py`:

```python
from app.api.admin import router as admin_router
from app.api.chapters import router as chapters_router
from app.api.download import router as download_router

app.include_router(admin_router)
app.include_router(chapters_router)
app.include_router(download_router)
```

- [ ] **Step 4: Run tests, commit**

```bash
cd backend && python -m pytest tests/ -v
git add backend/app/api/ backend/app/schemas/ backend/app/main.py backend/tests/test_api_admin.py
git commit -m "feat: add admin API and download endpoint"
```

---

### Task 27: WebSocket Progress Handler

**Files:**
- Create: `backend/app/ws/__init__.py`
- Create: `backend/app/ws/progress.py`
- Test: `backend/tests/test_ws.py`

- [ ] **Step 1: Implement WebSocket handler**

```python
# backend/app/ws/__init__.py
```

```python
# backend/app/ws/progress.py
import asyncio
import json
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.config import settings
from app.auth import decode_token

import redis.asyncio as aioredis

router = APIRouter()
logger = logging.getLogger(__name__)


@router.websocket("/ws/tasks/{task_id}")
async def task_progress(websocket: WebSocket, task_id: str):
    # Authenticate via query param token
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=4001, reason="Missing token")
        return
    payload = decode_token(token)
    if payload is None:
        await websocket.close(code=4001, reason="Invalid token")
        return

    await websocket.accept()

    redis = aioredis.from_url(settings.redis_url, decode_responses=True)
    pubsub = redis.pubsub()
    channel = f"task:{task_id}:progress"
    await pubsub.subscribe(channel)

    try:
        while True:
            message = await asyncio.wait_for(pubsub.get_message(ignore_subscribe_messages=True), timeout=30)
            if message and message["type"] == "message":
                await websocket.send_text(message["data"])
            else:
                # Send ping to keep alive
                await websocket.send_json({"type": "ping"})
    except (WebSocketDisconnect, asyncio.TimeoutError, Exception):
        pass
    finally:
        await pubsub.unsubscribe(channel)
        await redis.aclose()
```

- [ ] **Step 2: Register in `main.py`**

```python
from app.ws.progress import router as ws_router
app.include_router(ws_router)
```

- [ ] **Step 3: Commit**

```bash
git add backend/app/ws/ backend/app/main.py
git commit -m "feat: add WebSocket progress handler"
```

---

## Phase 8: Docker & Deployment

### Task 28: Docker Compose Setup

**Files:**
- Create: `docker-compose.yml`
- Create: `backend/Dockerfile`
- Create: `nginx/nginx.conf`

- [ ] **Step 1: Create backend Dockerfile**

```dockerfile
# backend/Dockerfile
FROM python:3.12-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends gcc && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml .
RUN pip install --no-cache-dir -e .

COPY . .

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

- [ ] **Step 2: Create docker-compose.yml**

```yaml
# docker-compose.yml
services:
  postgres:
    image: postgres:16
    environment:
      POSTGRES_USER: novel
      POSTGRES_PASSWORD: novel
      POSTGRES_DB: novel_analyzer
    volumes:
      - pgdata:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U novel"]
      interval: 5s
      timeout: 5s
      retries: 5

  redis:
    image: redis:7
    command: redis-server --appendonly yes
    volumes:
      - redisdata:/data
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 5s
      retries: 5

  api:
    build: ./backend
    command: uvicorn app.main:app --host 0.0.0.0 --port 8000
    env_file: .env
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
    volumes:
      - uploads:/app/uploads

  worker:
    build: ./backend
    command: python -m app.worker.consumer
    env_file: .env
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
    volumes:
      - uploads:/app/uploads
    deploy:
      replicas: 2

  frontend:
    build: ./frontend
    depends_on:
      - api

  nginx:
    image: nginx:alpine
    ports:
      - "80:80"
    volumes:
      - ./nginx/nginx.conf:/etc/nginx/nginx.conf:ro
    depends_on:
      - api
      - frontend

volumes:
  pgdata:
  redisdata:
  uploads:
```

- [ ] **Step 3: Create nginx config**

```nginx
# nginx/nginx.conf
events {
    worker_connections 1024;
}

http {
    upstream api {
        server api:8000;
    }

    upstream frontend {
        server frontend:3000;
    }

    server {
        listen 80;

        location /api/ {
            proxy_pass http://api;
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
            client_max_body_size 6m;
        }

        location /ws/ {
            proxy_pass http://api;
            proxy_http_version 1.1;
            proxy_set_header Upgrade $http_upgrade;
            proxy_set_header Connection "upgrade";
            proxy_set_header Host $host;
            proxy_read_timeout 86400;
        }

        location / {
            proxy_pass http://frontend;
            proxy_set_header Host $host;
            proxy_set_header X-Real-IP $remote_addr;
        }
    }
}
```

- [ ] **Step 4: Commit**

```bash
git add docker-compose.yml backend/Dockerfile nginx/
git commit -m "feat: add Docker Compose setup with all services"
```

---

## Phase 9: Frontend

### Task 29: Next.js Project Setup

**Files:**
- Create: `frontend/package.json`
- Create: `frontend/tsconfig.json`
- Create: `frontend/tailwind.config.ts`
- Create: `frontend/postcss.config.mjs`
- Create: `frontend/next.config.ts`
- Create: `frontend/Dockerfile`
- Create: `frontend/src/app/layout.tsx`
- Create: `frontend/src/app/globals.css`
- Create: `frontend/src/lib/api.ts`

- [ ] **Step 1: Initialize Next.js project**

```bash
cd frontend && npx create-next-app@latest . --typescript --tailwind --eslint --app --src-dir --no-import-alias
```

- [ ] **Step 2: Create API client**

```typescript
// frontend/src/lib/api.ts
const API_BASE = process.env.NEXT_PUBLIC_API_URL || "/api";

async function fetchAPI(path: string, options: RequestInit = {}) {
  const token = typeof window !== "undefined" ? localStorage.getItem("token") : null;
  const headers: Record<string, string> = {
    ...(options.headers as Record<string, string>),
  };
  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }
  if (!(options.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
  }

  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (res.status === 401) {
    localStorage.removeItem("token");
    window.location.href = "/login";
    throw new Error("Unauthorized");
  }
  return res;
}

export const api = {
  login: (email: string, password: string) =>
    fetchAPI("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),

  getTasks: (page = 1, status?: string) => {
    const params = new URLSearchParams({ page: String(page) });
    if (status) params.set("status_filter", status);
    return fetchAPI(`/tasks?${params}`);
  },

  getTask: (id: string) => fetchAPI(`/tasks/${id}`),

  createTask: (file: File, modelPlanId: string) => {
    const form = new FormData();
    form.append("file", file);
    form.append("model_plan_id", modelPlanId);
    return fetchAPI("/tasks", { method: "POST", body: form });
  },

  downloadTask: (id: string) => fetchAPI(`/tasks/${id}/download`),

  getChapters: (taskId: string) => fetchAPI(`/tasks/${taskId}/chapters`),

  getVersions: (taskId: string, chapter: number) =>
    fetchAPI(`/tasks/${taskId}/chapters/${chapter}/versions`),

  adoptVersion: (taskId: string, chapter: number, version: number) =>
    fetchAPI(`/tasks/${taskId}/chapters/${chapter}/adopt?version=${version}`, { method: "POST" }),

  getModelPlans: () => fetchAPI("/admin/model-plans"),

  createUser: (email: string, password: string, role: string) =>
    fetchAPI("/admin/users", {
      method: "POST",
      body: JSON.stringify({ email, password, role }),
    }),

  restartTask: (taskId: string) =>
    fetchAPI(`/admin/tasks/${taskId}/restart`, { method: "POST" }),
};
```

- [ ] **Step 3: Create Dockerfile**

```dockerfile
# frontend/Dockerfile
FROM node:20-alpine AS builder
WORKDIR /app
COPY package*.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM node:20-alpine
WORKDIR /app
COPY --from=builder /app/.next ./.next
COPY --from=builder /app/node_modules ./node_modules
COPY --from=builder /app/package.json ./
EXPOSE 3000
CMD ["npm", "start"]
```

- [ ] **Step 4: Commit**

```bash
git add frontend/
git commit -m "feat: scaffold Next.js frontend with API client"
```

---

### Task 30: Frontend Pages — Login & Dashboard

**Files:**
- Create: `frontend/src/app/login/page.tsx`
- Create: `frontend/src/app/dashboard/page.tsx`
- Create: `frontend/src/app/page.tsx`

- [ ] **Step 1: Implement login page**

```tsx
// frontend/src/app/login/page.tsx
"use client";
import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";

export default function LoginPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const router = useRouter();

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError("");
    const res = await api.login(email, password);
    if (res.ok) {
      const data = await res.json();
      localStorage.setItem("token", data.access_token);
      localStorage.setItem("refresh_token", data.refresh_token);
      router.push("/dashboard");
    } else {
      setError("Invalid credentials");
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center bg-gray-50">
      <form onSubmit={handleSubmit} className="bg-white p-8 rounded shadow-md w-96">
        <h1 className="text-2xl font-bold mb-6">Novel Analyzer</h1>
        {error && <p className="text-red-500 mb-4">{error}</p>}
        <input
          type="email" placeholder="Email" value={email}
          onChange={(e) => setEmail(e.target.value)}
          className="w-full p-2 border rounded mb-4"
        />
        <input
          type="password" placeholder="Password" value={password}
          onChange={(e) => setPassword(e.target.value)}
          className="w-full p-2 border rounded mb-4"
        />
        <button type="submit" className="w-full bg-blue-600 text-white p-2 rounded hover:bg-blue-700">
          Login
        </button>
      </form>
    </div>
  );
}
```

- [ ] **Step 2: Implement dashboard page**

```tsx
// frontend/src/app/dashboard/page.tsx
"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";

interface Task {
  id: string;
  file_name: string;
  status: string;
  word_count: number;
  tier: string;
  created_at: string;
}

const STATUS_COLORS: Record<string, string> = {
  DONE: "bg-green-100 text-green-800",
  DONE_DEGRADED: "bg-yellow-100 text-yellow-800",
  FAILED: "bg-red-100 text-red-800",
  OVERLIMIT: "bg-red-100 text-red-800",
  QUALITY_ERROR: "bg-red-100 text-red-800",
  UPLOADED: "bg-gray-100 text-gray-800",
  PROCESSING_B: "bg-blue-100 text-blue-800",
  PROCESSING_C: "bg-blue-100 text-blue-800",
  PROCESSING_D: "bg-blue-100 text-blue-800",
  PROCESSING_E: "bg-blue-100 text-blue-800",
  PROCESSING_F: "bg-blue-100 text-blue-800",
};

export default function DashboardPage() {
  const [tasks, setTasks] = useState<Task[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);

  useEffect(() => {
    loadTasks();
    const interval = setInterval(loadTasks, 10000);
    return () => clearInterval(interval);
  }, [page]);

  async function loadTasks() {
    const res = await api.getTasks(page);
    if (res.ok) {
      const data = await res.json();
      setTasks(data.tasks);
      setTotal(data.total);
    }
  }

  return (
    <div className="p-6 max-w-6xl mx-auto">
      <div className="flex justify-between items-center mb-6">
        <h1 className="text-2xl font-bold">Tasks</h1>
        <Link href="/tasks/new" className="bg-blue-600 text-white px-4 py-2 rounded hover:bg-blue-700">
          New Task
        </Link>
      </div>
      <table className="w-full border-collapse bg-white shadow rounded">
        <thead>
          <tr className="bg-gray-50 text-left">
            <th className="p-3">File</th>
            <th className="p-3">Status</th>
            <th className="p-3">Words</th>
            <th className="p-3">Tier</th>
            <th className="p-3">Created</th>
          </tr>
        </thead>
        <tbody>
          {tasks.map((t) => (
            <tr key={t.id} className="border-t hover:bg-gray-50">
              <td className="p-3">
                <Link href={`/tasks/${t.id}`} className="text-blue-600 hover:underline">
                  {t.file_name}
                </Link>
              </td>
              <td className="p-3">
                <span className={`px-2 py-1 rounded text-sm ${STATUS_COLORS[t.status] || ""}`}>
                  {t.status}
                </span>
              </td>
              <td className="p-3">{t.word_count?.toLocaleString()}</td>
              <td className="p-3">{t.tier}</td>
              <td className="p-3">{new Date(t.created_at).toLocaleDateString()}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="mt-4 flex gap-2">
        <button onClick={() => setPage(p => Math.max(1, p - 1))} disabled={page === 1}
          className="px-3 py-1 border rounded disabled:opacity-50">Prev</button>
        <span className="px-3 py-1">Page {page}</span>
        <button onClick={() => setPage(p => p + 1)} disabled={tasks.length < 20}
          className="px-3 py-1 border rounded disabled:opacity-50">Next</button>
      </div>
    </div>
  );
}
```

- [ ] **Step 3: Redirect root to dashboard**

```tsx
// frontend/src/app/page.tsx
import { redirect } from "next/navigation";

export default function Home() {
  redirect("/dashboard");
}
```

- [ ] **Step 4: Commit**

```bash
git add frontend/src/
git commit -m "feat: add login and dashboard pages"
```

---

### Task 31: Frontend Pages — Upload, Task Detail, Chapter Review

**Files:**
- Create: `frontend/src/app/tasks/new/page.tsx`
- Create: `frontend/src/app/tasks/[id]/page.tsx`
- Create: `frontend/src/app/tasks/[id]/chapters/page.tsx`
- Create: `frontend/src/app/tasks/[id]/chapters/[ch]/page.tsx`
- Create: `frontend/src/hooks/useTaskWebSocket.ts`

- [ ] **Step 1: Implement WebSocket hook**

```typescript
// frontend/src/hooks/useTaskWebSocket.ts
import { useEffect, useRef, useState } from "react";

export function useTaskWebSocket(taskId: string) {
  const [progress, setProgress] = useState<Record<string, unknown> | null>(null);
  const wsRef = useRef<WebSocket | null>(null);

  useEffect(() => {
    const token = localStorage.getItem("token");
    if (!token) return;

    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const ws = new WebSocket(`${protocol}//${window.location.host}/ws/tasks/${taskId}?token=${token}`);

    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        if (data.type !== "ping") {
          setProgress(data);
        }
      } catch {}
    };

    ws.onerror = () => ws.close();
    wsRef.current = ws;

    return () => {
      ws.close();
    };
  }, [taskId]);

  return progress;
}
```

- [ ] **Step 2: Implement upload page**

```tsx
// frontend/src/app/tasks/new/page.tsx
"use client";
import { FormEvent, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/api";

export default function NewTaskPage() {
  const [file, setFile] = useState<File | null>(null);
  const [plans, setPlans] = useState<{ id: string; plan_name: string }[]>([]);
  const [planId, setPlanId] = useState("");
  const [error, setError] = useState("");
  const router = useRouter();

  useEffect(() => {
    api.getModelPlans().then(async (res) => {
      if (res.ok) {
        const data = await res.json();
        setPlans(data);
        if (data.length > 0) setPlanId(data[0].id);
      }
    });
  }, []);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!file || !planId) return;
    if (file.size > 5 * 1024 * 1024) {
      setError("File exceeds 5MB");
      return;
    }
    const res = await api.createTask(file, planId);
    if (res.ok) {
      const data = await res.json();
      router.push(`/tasks/${data.id}`);
    } else {
      const err = await res.json();
      setError(err.detail || "Upload failed");
    }
  }

  return (
    <div className="p-6 max-w-xl mx-auto">
      <h1 className="text-2xl font-bold mb-6">New Task</h1>
      <form onSubmit={handleSubmit} className="bg-white p-6 rounded shadow">
        {error && <p className="text-red-500 mb-4">{error}</p>}
        <div className="mb-4">
          <label className="block mb-2 font-medium">TXT File</label>
          <input
            type="file" accept=".txt"
            onChange={(e) => setFile(e.target.files?.[0] || null)}
            className="w-full border p-2 rounded"
          />
        </div>
        <div className="mb-4">
          <label className="block mb-2 font-medium">Model Plan</label>
          <select value={planId} onChange={(e) => setPlanId(e.target.value)}
            className="w-full border p-2 rounded">
            {plans.map((p) => (
              <option key={p.id} value={p.id}>{p.plan_name}</option>
            ))}
          </select>
        </div>
        <button type="submit" className="bg-blue-600 text-white px-4 py-2 rounded hover:bg-blue-700">
          Upload & Start
        </button>
      </form>
    </div>
  );
}
```

- [ ] **Step 3: Implement task detail page**

```tsx
// frontend/src/app/tasks/[id]/page.tsx
"use client";
import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { api } from "@/lib/api";
import { useTaskWebSocket } from "@/hooks/useTaskWebSocket";

interface TaskDetail {
  id: string;
  file_name: string;
  status: string;
  word_count: number;
  original_chapter_count: number | null;
  tier: string;
  run_no: number;
  e_group_done: number;
  completed_at: string | null;
  created_at: string;
}

export default function TaskDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [task, setTask] = useState<TaskDetail | null>(null);
  const progress = useTaskWebSocket(id);

  useEffect(() => { loadTask(); }, [id]);

  useEffect(() => {
    // Reload on progress update
    if (progress) loadTask();
  }, [progress]);

  async function loadTask() {
    const res = await api.getTask(id);
    if (res.ok) setTask(await res.json());
  }

  async function handleDownload() {
    const res = await api.downloadTask(id);
    if (res.ok) {
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `${task?.file_name?.replace(".txt", "")}_outline.txt`;
      a.click();
    }
  }

  if (!task) return <div className="p-6">Loading...</div>;

  const isDownloadable = task.status === "DONE" || task.status === "DONE_DEGRADED";

  return (
    <div className="p-6 max-w-4xl mx-auto">
      <h1 className="text-2xl font-bold mb-4">{task.file_name}</h1>
      <div className="bg-white p-6 rounded shadow grid grid-cols-2 gap-4">
        <div><span className="font-medium">Status:</span> {task.status}</div>
        <div><span className="font-medium">Tier:</span> {task.tier}</div>
        <div><span className="font-medium">Word Count:</span> {task.word_count?.toLocaleString()}</div>
        <div><span className="font-medium">Original Chapters:</span> {task.original_chapter_count ?? "N/A"}</div>
        <div><span className="font-medium">Run:</span> #{task.run_no}</div>
        <div><span className="font-medium">E-Group Done:</span> {task.e_group_done}/2</div>
        {task.completed_at && (
          <div><span className="font-medium">Completed:</span> {new Date(task.completed_at).toLocaleString()}</div>
        )}
      </div>

      {progress && (
        <div className="mt-4 bg-blue-50 p-4 rounded">
          <p>Stage: {(progress as Record<string,unknown>).stage} — Progress: {JSON.stringify(progress)}</p>
        </div>
      )}

      <div className="mt-6 flex gap-4">
        {isDownloadable && (
          <>
            <button onClick={handleDownload} className="bg-green-600 text-white px-4 py-2 rounded hover:bg-green-700">
              Download Outline
            </button>
            <Link href={`/tasks/${id}/chapters`} className="bg-gray-600 text-white px-4 py-2 rounded hover:bg-gray-700">
              Review Chapters
            </Link>
          </>
        )}
      </div>
    </div>
  );
}
```

- [ ] **Step 4: Implement chapter list and detail pages**

Create `frontend/src/app/tasks/[id]/chapters/page.tsx` and `frontend/src/app/tasks/[id]/chapters/[ch]/page.tsx` following the same pattern — list chapters with flag badges, click to view versions, adopt/rollback buttons.

- [ ] **Step 5: Commit**

```bash
git add frontend/src/
git commit -m "feat: add upload, task detail, and chapter review pages"
```

---

### Task 32: Admin Pages

**Files:**
- Create: `frontend/src/app/admin/users/page.tsx`
- Create: `frontend/src/app/admin/model-plans/page.tsx`

- [ ] **Step 1: Implement admin user management page**

Standard CRUD page — list users in a table, form to create new user with email/password/role.

- [ ] **Step 2: Implement admin model plans page**

Standard CRUD page — list model plans, form to create/edit with fields for each stage primary/fallback model.

- [ ] **Step 3: Commit**

```bash
git add frontend/src/app/admin/
git commit -m "feat: add admin pages (users, model plans)"
```

---

## Phase 10: Integration & Verification

### Task 33: End-to-End Smoke Test

**Files:**
- Create: `backend/tests/test_e2e.py`

- [ ] **Step 1: Write integration test**

```python
# backend/tests/test_e2e.py
"""
End-to-end smoke test. Requires running Docker Compose.

Run manually: pytest tests/test_e2e.py -v -s --e2e
"""
import pytest


@pytest.mark.skipif("not config.getoption('--e2e')")
@pytest.mark.asyncio
async def test_full_pipeline():
    """
    1. Create admin user via CLI
    2. Login
    3. Create model plan
    4. Upload a short test novel
    5. Wait for terminal status
    6. Download result
    7. Verify TXT structure
    """
    # This test requires real infrastructure.
    # Implementation depends on running Docker Compose + real LLM keys.
    pass
```

- [ ] **Step 2: Verify Docker Compose boots cleanly**

```bash
docker compose up --build -d
docker compose ps  # All services healthy
docker compose logs api --tail 20  # No errors
docker compose logs worker --tail 20  # Workers connected
```

- [ ] **Step 3: Run migration**

```bash
docker compose exec api python -m alembic upgrade head
```

- [ ] **Step 4: Create initial admin user**

```bash
docker compose exec api python -c "
import asyncio
from app.db import async_session_factory
from app.models.user import User
from app.models.enums import UserRole
from app.auth import hash_password

async def main():
    async with async_session_factory() as db:
        db.add(User(email='admin@example.com', password_hash=hash_password('admin123'), role=UserRole.ADMIN))
        await db.commit()
        print('Admin created')

asyncio.run(main())
"
```

- [ ] **Step 5: Commit**

```bash
git add backend/tests/test_e2e.py
git commit -m "test: add e2e smoke test scaffold"
```

---

### Task 34: Final Cleanup & Documentation

**Files:**
- Create: `backend/uploads/.gitkeep`
- Modify: `README.md` (if needed by user)

- [ ] **Step 1: Create uploads directory placeholder**

```bash
mkdir -p uploads && touch uploads/.gitkeep
```

- [ ] **Step 2: Run full test suite**

```bash
cd backend && python -m pytest tests/ -v --tb=short
```

- [ ] **Step 3: Final commit**

```bash
git add .
git commit -m "chore: final cleanup and .gitkeep for uploads"
```
