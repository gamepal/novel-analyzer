# Single-Session Login Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 同一账号新设备登录后，服务端立即让旧设备 session 失效，并通过全站 `/ws/user` 主动推送把旧设备弹模态踢下线。

**Architecture:** Redis 单槽 session（`session:{uid}` 存 `sid`）+ JWT 加 `sid` 声明 + `user:{uid}:events` pubsub 广播 revoke。前端全站 `/ws/user` 收到 revoke 帧后弹模态；REST 401 `session_revoked` 作兜底，统一经模块级 `triggerRevocation()` 入口，模态只弹一次。

**Tech Stack:** FastAPI + redis.asyncio + python-jose JWT（已有）；fakeredis（新增，测试用）；Next.js 客户端组件 + WebSocket 原生 API。

**Spec:** `docs/superpowers/specs/2026-04-20-single-session-login-design.md`

---

## File Structure

### Backend

**Create:**
- `backend/app/services/session.py` — Redis 会话服务（create / verify / revoke / broadcast）
- `backend/app/ws/user.py` — `/ws/user` 全站 WS 端点
- `backend/tests/test_session_service.py` — 会话服务单元测试
- `backend/tests/test_auth_session.py` — 登录踢人集成测试
- `backend/tests/test_ws_user.py` — WS 握手 + revoke 推送测试

**Modify:**
- `backend/app/auth.py` — `create_access_token` / `create_refresh_token` 签入 `sid`
- `backend/app/schemas/auth.py` — （可能新增 `SignoutRequest`，视需要）
- `backend/app/api/auth.py` — login/refresh/signout 改为协同 session service
- `backend/app/api/deps.py` — `get_current_user` 校验 sid；新增 `get_redis()` 依赖
- `backend/app/ws/progress.py` — 握手加 sid 校验，复用 helper
- `backend/app/main.py` — 挂 `/ws/user` 路由
- `backend/requirements.txt` — 加 `fakeredis>=2.20`

### Frontend

**Create:**
- `frontend/src/lib/auth.ts` — token 存取 + refresh single-flight
- `frontend/src/lib/session.ts` — WS 客户端 + `triggerRevocation()` 入口
- `frontend/src/components/SessionWatcher.tsx` — 挂载 WS 并渲染模态
- `frontend/src/components/SessionRevokedModal.tsx` — 踢下线模态

**Modify:**
- `frontend/src/app/layout.tsx` — 根节点挂 `<SessionWatcher />`
- `frontend/src/lib/api.ts` — 401 分流：`session_revoked` vs `invalid_token`
- `frontend/src/app/login/page.tsx` — 同时存 `access_token` + `refresh_token`

---

## Execution Order Rationale

先后端再前端。后端顺序：
1. 工具层（fakeredis 依赖、redis 依赖注入）
2. 数据层（JWT sid、session service）
3. API 层（login/refresh/signout、deps 校验）
4. WS 层（/ws/user、progress sid 校验）

前端顺序：
5. 数据层（auth.ts）
6. WS 层（session.ts）
7. UI 层（modal + watcher）
8. 集成改造（api.ts、login page、layout）

每个 Task 独立可测、可提交。

---

## Task 1: 添加 fakeredis 测试依赖

**Files:**
- Modify: `backend/requirements.txt`

- [ ] **Step 1: 查看当前 requirements.txt**

Run:
```bash
cat backend/requirements.txt
```

- [ ] **Step 2: 追加 fakeredis 依赖**

在 `backend/requirements.txt` 末尾追加一行（若原本未换行先加换行）：
```
fakeredis>=2.20
```

- [ ] **Step 3: 安装依赖**

Run:
```bash
cd backend && pip install -e . && pip install fakeredis
```

Expected: `Successfully installed fakeredis-...`

- [ ] **Step 4: 验证可导入**

Run:
```bash
cd backend && python -c "import fakeredis.aioredis; print('ok')"
```
Expected: 输出 `ok`

- [ ] **Step 5: Commit**

```bash
git add backend/requirements.txt
git commit -m "chore: add fakeredis for session tests"
```

---

## Task 2: 创建 Redis 依赖注入（get_redis）

**Files:**
- Modify: `backend/app/api/deps.py`
- Test: `backend/tests/test_session_service.py`（先建空文件以便后续任务）

后端已有 `app/infra/redis_client.py`，但它是 worker 用的 RedisClient 类，每次 new。对 API 路径我们用更轻量的"全局单例 redis.asyncio.Redis + FastAPI lifespan 管理"。

- [ ] **Step 1: 写一个失败的冒烟测试**

创建 `backend/tests/test_session_service.py`：

```python
import pytest
import fakeredis.aioredis


@pytest.fixture
async def redis():
    client = fakeredis.aioredis.FakeRedis(decode_responses=True)
    yield client
    await client.aclose()


async def test_redis_fixture_basic(redis):
    await redis.set("k", "v")
    assert await redis.get("k") == "v"
```

- [ ] **Step 2: 运行测试，确认能跑**

Run:
```bash
cd backend && pytest tests/test_session_service.py -v
```
Expected: PASS（纯 fakeredis smoke test，无需改代码）

- [ ] **Step 3: 在 deps.py 添加 get_redis 依赖**

修改 `backend/app/api/deps.py`，在文件顶部 import 处追加：

```python
import redis.asyncio as aioredis

from app.config import settings
```

在文件末尾追加：

```python
_redis_pool: aioredis.Redis | None = None


async def get_redis() -> aioredis.Redis:
    """Shared Redis client for API path. Tests override via dependency_overrides."""
    global _redis_pool
    if _redis_pool is None:
        _redis_pool = aioredis.from_url(settings.redis_url, decode_responses=True)
    return _redis_pool
```

- [ ] **Step 4: 验证仍可 import**

Run:
```bash
cd backend && python -c "from app.api.deps import get_redis; print('ok')"
```
Expected: `ok`

- [ ] **Step 5: Commit**

```bash
git add backend/app/api/deps.py backend/tests/test_session_service.py
git commit -m "feat: add get_redis dependency for API session storage"
```

---

## Task 3: 实现 session service — create/verify

**Files:**
- Create: `backend/app/services/session.py`
- Test: `backend/tests/test_session_service.py`

**核心数据形状**：

```
Redis Hash: session:{user_id}
  sid         -> <uuid4 string>
  issued_at   -> <iso8601 utc>
  ip          -> <str>
  ua          -> <str>
TTL: refresh_token_expire_days 天
```

- [ ] **Step 1: 写 create/verify 的失败测试**

追加到 `backend/tests/test_session_service.py`：

```python
from datetime import datetime, timezone

from app.services.session import (
    create_session,
    verify_session,
    SESSION_KEY_FMT,
)


async def test_create_session_stores_sid_and_ttl(redis):
    user_id = "u1"
    sid = await create_session(
        redis, user_id, ip="1.2.3.4", ua="pytest", ttl_seconds=600
    )
    assert isinstance(sid, str) and len(sid) >= 16

    key = SESSION_KEY_FMT.format(user_id=user_id)
    stored = await redis.hgetall(key)
    assert stored["sid"] == sid
    assert stored["ip"] == "1.2.3.4"
    assert stored["ua"] == "pytest"
    assert "issued_at" in stored

    ttl = await redis.ttl(key)
    assert 0 < ttl <= 600


async def test_create_session_overwrites_old_and_returns_old_sid(redis):
    from app.services.session import create_session_with_old_sid

    user_id = "u1"
    old = await create_session(redis, user_id, ip="a", ua="b", ttl_seconds=600)
    new_sid, prev = await create_session_with_old_sid(
        redis, user_id, ip="c", ua="d", ttl_seconds=600
    )
    assert new_sid != old
    assert prev == old
    stored = await redis.hget(SESSION_KEY_FMT.format(user_id=user_id), "sid")
    assert stored == new_sid


async def test_verify_session_matches(redis):
    user_id = "u1"
    sid = await create_session(redis, user_id, ip="", ua="", ttl_seconds=600)
    assert await verify_session(redis, user_id, sid) is True
    assert await verify_session(redis, user_id, "other") is False


async def test_verify_session_no_key(redis):
    assert await verify_session(redis, "ghost", "x") is False
```

- [ ] **Step 2: 运行测试，确认失败**

Run:
```bash
cd backend && pytest tests/test_session_service.py -v
```
Expected: FAIL — `ModuleNotFoundError: No module named 'app.services.session'`

- [ ] **Step 3: 实现最小版本**

创建 `backend/app/services/session.py`：

```python
import json
import uuid
from datetime import datetime, timezone

import redis.asyncio as aioredis

SESSION_KEY_FMT = "session:{user_id}"
EVENTS_CHANNEL_FMT = "user:{user_id}:events"


async def create_session(
    redis: aioredis.Redis,
    user_id: str,
    ip: str,
    ua: str,
    ttl_seconds: int,
) -> str:
    """Overwrite user's active session with a new sid. Returns the new sid."""
    new_sid, _ = await create_session_with_old_sid(
        redis, user_id, ip=ip, ua=ua, ttl_seconds=ttl_seconds
    )
    return new_sid


async def create_session_with_old_sid(
    redis: aioredis.Redis,
    user_id: str,
    ip: str,
    ua: str,
    ttl_seconds: int,
) -> tuple[str, str | None]:
    """Like create_session, but also returns the previous sid (or None)."""
    key = SESSION_KEY_FMT.format(user_id=user_id)
    old_sid = await redis.hget(key, "sid")
    new_sid = uuid.uuid4().hex
    await redis.hset(
        key,
        mapping={
            "sid": new_sid,
            "issued_at": datetime.now(timezone.utc).isoformat(),
            "ip": ip,
            "ua": ua,
        },
    )
    await redis.expire(key, ttl_seconds)
    return new_sid, old_sid


async def verify_session(
    redis: aioredis.Redis, user_id: str, sid: str
) -> bool:
    key = SESSION_KEY_FMT.format(user_id=user_id)
    stored = await redis.hget(key, "sid")
    return stored is not None and stored == sid
```

- [ ] **Step 4: 运行测试，确认全部通过**

Run:
```bash
cd backend && pytest tests/test_session_service.py -v
```
Expected: 4 PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/session.py backend/tests/test_session_service.py
git commit -m "feat: add session service with create/verify primitives"
```

---

## Task 4: session service — revoke + broadcast

**Files:**
- Modify: `backend/app/services/session.py`
- Test: `backend/tests/test_session_service.py`

- [ ] **Step 1: 写失败的广播测试**

追加到 `backend/tests/test_session_service.py`：

```python
import asyncio


async def test_broadcast_revoke_publishes_message(redis):
    from app.services.session import broadcast_revoke, EVENTS_CHANNEL_FMT

    user_id = "u1"
    channel = EVENTS_CHANNEL_FMT.format(user_id=user_id)
    pubsub = redis.pubsub()
    await pubsub.subscribe(channel)
    # 丢弃订阅确认消息
    await pubsub.get_message(timeout=1)

    await broadcast_revoke(redis, user_id, revoked_sid="old-sid")
    msg = await asyncio.wait_for(
        pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0), timeout=2.0
    )
    assert msg is not None
    data = json.loads(msg["data"])
    assert data["type"] == "session_revoked"
    assert data["sid"] == "old-sid"
    assert "ts" in data

    await pubsub.unsubscribe(channel)
    await pubsub.aclose()


async def test_revoke_session_deletes_and_broadcasts(redis):
    from app.services.session import revoke_session, SESSION_KEY_FMT

    user_id = "u1"
    await create_session(redis, user_id, ip="", ua="", ttl_seconds=600)
    key = SESSION_KEY_FMT.format(user_id=user_id)
    assert await redis.exists(key) == 1

    revoked_sid = await revoke_session(redis, user_id)
    assert revoked_sid is not None
    assert await redis.exists(key) == 0


async def test_revoke_session_noop_when_absent(redis):
    from app.services.session import revoke_session

    result = await revoke_session(redis, "ghost")
    assert result is None
```

- [ ] **Step 2: 运行测试，确认失败**

Run:
```bash
cd backend && pytest tests/test_session_service.py -v
```
Expected: 3 new tests FAIL with `ImportError`

- [ ] **Step 3: 实现 broadcast + revoke**

追加到 `backend/app/services/session.py`：

```python
async def broadcast_revoke(
    redis: aioredis.Redis, user_id: str, revoked_sid: str
) -> None:
    """Publish a session_revoked event. Only WS connections with matching sid react."""
    channel = EVENTS_CHANNEL_FMT.format(user_id=user_id)
    payload = {
        "type": "session_revoked",
        "sid": revoked_sid,
        "ts": datetime.now(timezone.utc).isoformat(),
    }
    await redis.publish(channel, json.dumps(payload))


async def revoke_session(
    redis: aioredis.Redis, user_id: str
) -> str | None:
    """Delete session key and broadcast revoke. Returns the revoked sid, or None."""
    key = SESSION_KEY_FMT.format(user_id=user_id)
    old_sid = await redis.hget(key, "sid")
    if old_sid is None:
        return None
    await redis.delete(key)
    await broadcast_revoke(redis, user_id, revoked_sid=old_sid)
    return old_sid
```

- [ ] **Step 4: 运行测试，确认全部通过**

Run:
```bash
cd backend && pytest tests/test_session_service.py -v
```
Expected: 7 PASS

- [ ] **Step 5: Commit**

```bash
git add backend/app/services/session.py backend/tests/test_session_service.py
git commit -m "feat: session service revoke + pubsub broadcast"
```

---

## Task 5: JWT 加入 sid 声明

**Files:**
- Modify: `backend/app/auth.py`
- Modify: `backend/tests/test_auth.py`

- [ ] **Step 1: 写失败的测试**

追加到 `backend/tests/test_auth.py`：

```python
def test_access_token_includes_sid():
    token = create_access_token(subject="u1", role="user", sid="abc123")
    payload = decode_token(token)
    assert payload["sid"] == "abc123"


def test_refresh_token_includes_sid():
    token = create_refresh_token(subject="u1", sid="abc123")
    payload = decode_token(token)
    assert payload["sid"] == "abc123"
```

- [ ] **Step 2: 运行测试，确认失败**

Run:
```bash
cd backend && pytest tests/test_auth.py -v
```
Expected: FAIL — `create_access_token() got an unexpected keyword argument 'sid'`

- [ ] **Step 3: 修改 `app/auth.py`**

替换两个 create 函数：

```python
def create_access_token(subject: str, role: str, sid: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.access_token_expire_minutes)
    payload = {"sub": subject, "role": role, "type": "access", "sid": sid, "exp": expire}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def create_refresh_token(subject: str, sid: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(days=settings.refresh_token_expire_days)
    payload = {"sub": subject, "type": "refresh", "sid": sid, "exp": expire}
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)
```

**注意**：其他旧测试调用 `create_access_token(subject, role)` 少了 `sid` 参数，需要修复。

- [ ] **Step 4: 修复旧测试**

修改 `backend/tests/test_auth.py` 里旧的 `test_create_and_decode_access_token` / `test_create_and_decode_refresh_token` / `test_decode_tampered_token`，在调用处加 `sid="test-sid"`，并在断言加 `assert payload["sid"] == "test-sid"`（前两个测试）。

- [ ] **Step 5: 运行所有 auth 测试**

Run:
```bash
cd backend && pytest tests/test_auth.py -v
```
Expected: 全部 PASS（原有 5 个 + 新增 2 个 = 7 个）

- [ ] **Step 6: Commit**

```bash
git add backend/app/auth.py backend/tests/test_auth.py
git commit -m "feat: add sid claim to access and refresh JWT"
```

---

## Task 6: Login / Refresh / Signout 接入 session service

**Files:**
- Modify: `backend/app/api/auth.py`
- Create: `backend/tests/test_auth_session.py`

需要：
- Login 调 `create_session_with_old_sid` → 如果 `old_sid` 非空则 `broadcast_revoke`
- Refresh：校验 JWT + verify_session，全部通过后**不新建 session**，只签发新 access（保留原 sid）
- Signout：`revoke_session`

- [ ] **Step 1: 写失败的集成测试**

创建 `backend/tests/test_auth_session.py`：

```python
import pytest
import fakeredis.aioredis
from httpx import AsyncClient, ASGITransport
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.main import app
from app.api.deps import get_db, get_redis
from app.models.base import Base
from app.models.user import User
from app.auth import hash_password


@pytest.fixture
async def fake_redis():
    client = fakeredis.aioredis.FakeRedis(decode_responses=True)
    yield client
    await client.aclose()


@pytest.fixture
async def test_engine():
    engine = create_async_engine("sqlite+aiosqlite:///./test_session.db")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.fixture
async def client(fake_redis, test_engine):
    session_factory = async_sessionmaker(test_engine, expire_on_commit=False)

    async def override_db():
        async with session_factory() as s:
            yield s

    async def override_redis():
        return fake_redis

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_redis] = override_redis
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture
async def user(test_engine):
    session_factory = async_sessionmaker(test_engine, expire_on_commit=False)
    async with session_factory() as s:
        u = User(email="a@b.com", password_hash=hash_password("pw"), role="user")
        s.add(u)
        await s.commit()
        await s.refresh(u)
        return u


async def test_second_login_revokes_first(client, user):
    r1 = await client.post("/api/auth/login", json={"email": "a@b.com", "password": "pw"})
    assert r1.status_code == 200
    token_a = r1.json()["access_token"]

    r2 = await client.post("/api/auth/login", json={"email": "a@b.com", "password": "pw"})
    assert r2.status_code == 200
    token_b = r2.json()["access_token"]
    assert token_a != token_b

    # 用 A 的 token 打任意受保护接口 → 401 session_revoked
    r = await client.get("/api/tasks", headers={"Authorization": f"Bearer {token_a}"})
    assert r.status_code == 401
    assert r.json()["detail"] == "session_revoked"

    # B 的 token 仍有效
    r = await client.get("/api/tasks", headers={"Authorization": f"Bearer {token_b}"})
    assert r.status_code == 200


async def test_revoked_refresh_token_rejected(client, user):
    r1 = await client.post("/api/auth/login", json={"email": "a@b.com", "password": "pw"})
    refresh_a = r1.json()["refresh_token"]

    await client.post("/api/auth/login", json={"email": "a@b.com", "password": "pw"})

    r = await client.post("/api/auth/refresh", json={"refresh_token": refresh_a})
    assert r.status_code == 401
    assert r.json()["detail"] == "session_revoked"


async def test_refresh_keeps_sid(client, user):
    r1 = await client.post("/api/auth/login", json={"email": "a@b.com", "password": "pw"})
    refresh = r1.json()["refresh_token"]

    r2 = await client.post("/api/auth/refresh", json={"refresh_token": refresh})
    assert r2.status_code == 200
    new_access = r2.json()["access_token"]

    # refresh 后 access 仍可用
    r = await client.get("/api/tasks", headers={"Authorization": f"Bearer {new_access}"})
    assert r.status_code == 200


async def test_signout_revokes_session(client, user, fake_redis):
    r1 = await client.post("/api/auth/login", json={"email": "a@b.com", "password": "pw"})
    access = r1.json()["access_token"]

    r = await client.post("/api/auth/signout", headers={"Authorization": f"Bearer {access}"})
    assert r.status_code == 200

    r = await client.get("/api/tasks", headers={"Authorization": f"Bearer {access}"})
    assert r.status_code == 401
    assert r.json()["detail"] == "session_revoked"
```

- [ ] **Step 2: 运行测试，确认失败**

Run:
```bash
cd backend && pytest tests/test_auth_session.py -v
```
Expected: FAIL — 预计 `detail` 不等于 `session_revoked`（旧 login 未接 session）

- [ ] **Step 3: 改写 `app/api/auth.py`**

整体替换为：

```python
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
import redis.asyncio as aioredis

from app.api.deps import get_db, get_redis, get_current_user
from app.auth import create_access_token, create_refresh_token, decode_token, verify_password
from app.config import settings
from app.models.user import User
from app.schemas.auth import LoginRequest, RefreshRequest, TokenResponse
from app.services.session import (
    create_session_with_old_sid,
    revoke_session,
    verify_session,
    broadcast_revoke,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _session_ttl_seconds() -> int:
    return settings.refresh_token_expire_days * 24 * 3600


@router.post("/login", response_model=TokenResponse)
async def login(
    body: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
) -> TokenResponse:
    result = await db.execute(select(User).where(User.email == body.email))
    user = result.scalar_one_or_none()
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    ip = request.client.host if request.client else ""
    ua = request.headers.get("user-agent", "")
    try:
        new_sid, old_sid = await create_session_with_old_sid(
            redis, str(user.id), ip=ip, ua=ua, ttl_seconds=_session_ttl_seconds()
        )
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="service_unavailable",
        )

    if old_sid:
        await broadcast_revoke(redis, str(user.id), revoked_sid=old_sid)

    role = user.role if isinstance(user.role, str) else user.role.value
    access = create_access_token(subject=str(user.id), role=role, sid=new_sid)
    refresh = create_refresh_token(subject=str(user.id), sid=new_sid)
    return TokenResponse(access_token=access, refresh_token=refresh)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    body: RefreshRequest,
    db: AsyncSession = Depends(get_db),
    redis: aioredis.Redis = Depends(get_redis),
) -> TokenResponse:
    payload = decode_token(body.refresh_token)
    if payload is None or payload.get("type") != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid_token",
        )
    user_id = payload.get("sub")
    sid = payload.get("sid")
    if not user_id or not sid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid_token",
        )

    try:
        ok = await verify_session(redis, user_id, sid)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="session_unavailable",
        )
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="session_revoked",
        )

    from uuid import UUID

    result = await db.execute(select(User).where(User.id == UUID(user_id)))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )
    role = user.role if isinstance(user.role, str) else user.role.value
    access = create_access_token(subject=str(user.id), role=role, sid=sid)
    refresh_tok = create_refresh_token(subject=str(user.id), sid=sid)
    return TokenResponse(access_token=access, refresh_token=refresh_tok)


@router.post("/signout")
async def signout(
    user: User = Depends(get_current_user),
    redis: aioredis.Redis = Depends(get_redis),
) -> dict:
    await revoke_session(redis, str(user.id))
    return {"message": "Signed out successfully"}
```

- [ ] **Step 4: 运行 `test_auth_session.py`，确认仍有失败**

Run:
```bash
cd backend && pytest tests/test_auth_session.py -v
```

Expected: 登录路径通过；但 `/api/tasks` 401 大概率还没带 `detail=session_revoked`（deps 还没改）。Task 7 处理。

- [ ] **Step 5: Commit**

```bash
git add backend/app/api/auth.py backend/tests/test_auth_session.py
git commit -m "feat: login/refresh/signout integrate with session service"
```

---

## Task 7: `get_current_user` 校验 sid

**Files:**
- Modify: `backend/app/api/deps.py`

- [ ] **Step 1: 跑 Task 6 的测试，确认还有失败**

Run:
```bash
cd backend && pytest tests/test_auth_session.py -v
```
Expected: `test_second_login_revokes_first` 和 `test_signout_revokes_session` 仍断言失败（detail 不匹配）

- [ ] **Step 2: 修改 `get_current_user`**

`backend/app/api/deps.py` 里整体替换 `get_current_user`：

```python
import redis.asyncio as aioredis_types  # 为避免重名，上面 import 已用 aioredis

async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db),
    redis=Depends(get_redis),
) -> User:
    from app.services.session import verify_session

    payload = decode_token(credentials.credentials)
    if payload is None or payload.get("type") != "access":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid_token"
        )
    user_id = payload.get("sub")
    sid = payload.get("sid")
    if not user_id or not sid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid_token"
        )

    try:
        ok = await verify_session(redis, user_id, sid)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="session_unavailable",
        )
    if not ok:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="session_revoked"
        )

    result = await db.execute(select(User).where(User.id == UUID(user_id)))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found"
        )
    return user
```

- [ ] **Step 3: 重跑测试**

Run:
```bash
cd backend && pytest tests/test_auth_session.py -v
```
Expected: 全部 4 PASS

- [ ] **Step 4: 回归**

Run:
```bash
cd backend && pytest -x
```
Expected: 全部 PASS（其他测试不触碰 Redis/session 路径）

- [ ] **Step 5: Commit**

```bash
git add backend/app/api/deps.py
git commit -m "feat: get_current_user verifies session sid"
```

---

## Task 8: `/ws/user` 端点

**Files:**
- Create: `backend/app/ws/user.py`
- Modify: `backend/app/main.py`
- Create: `backend/tests/test_ws_user.py`

- [ ] **Step 1: 写失败的 WS 测试**

创建 `backend/tests/test_ws_user.py`：

```python
import asyncio
import json
import pytest
import fakeredis.aioredis
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.main import app
from app.api.deps import get_db, get_redis
from app.models.base import Base
from app.models.user import User
from app.auth import create_access_token, hash_password
from app.services.session import create_session, revoke_session


@pytest.fixture
def fake_redis():
    client = fakeredis.aioredis.FakeRedis(decode_responses=True)
    yield client


@pytest.fixture
async def setup(fake_redis):
    engine = create_async_engine("sqlite+aiosqlite:///./test_ws.db")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as s:
        u = User(email="w@x.com", password_hash=hash_password("pw"), role="user")
        s.add(u)
        await s.commit()
        await s.refresh(u)
        user_id = str(u.id)

    async def override_db():
        async with session_factory() as s:
            yield s

    async def override_redis():
        return fake_redis

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_redis] = override_redis
    yield user_id
    app.dependency_overrides.clear()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


def test_ws_user_missing_token(setup):
    with TestClient(app) as c:
        with pytest.raises(Exception):
            with c.websocket_connect("/ws/user"):
                pass


@pytest.mark.asyncio
async def test_ws_user_invalid_token(setup, fake_redis):
    with TestClient(app) as c:
        with pytest.raises(Exception):
            with c.websocket_connect("/ws/user?token=garbage"):
                pass


@pytest.mark.asyncio
async def test_ws_user_revoked_session_on_handshake(setup, fake_redis):
    user_id = setup
    token = create_access_token(subject=user_id, role="user", sid="stale-sid")
    # 故意不 create_session → 握手就应 4401
    with TestClient(app) as c:
        with pytest.raises(Exception):
            with c.websocket_connect(f"/ws/user?token={token}"):
                pass


@pytest.mark.asyncio
async def test_ws_user_receives_revoke_frame(setup, fake_redis):
    user_id = setup
    sid = await create_session(fake_redis, user_id, ip="", ua="", ttl_seconds=600)
    token = create_access_token(subject=user_id, role="user", sid=sid)

    with TestClient(app) as c:
        with c.websocket_connect(f"/ws/user?token={token}") as ws:
            # 触发 revoke
            await revoke_session(fake_redis, user_id)
            # 收到广播帧
            frame = ws.receive_json()
            assert frame["type"] == "session_revoked"
            assert frame["sid"] == sid
```

- [ ] **Step 2: 运行测试，确认失败**

Run:
```bash
cd backend && pytest tests/test_ws_user.py -v
```
Expected: FAIL — 404 或 500（`/ws/user` 未注册）

- [ ] **Step 3: 创建 `app/ws/user.py`**

```python
import json
import logging

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
import redis.asyncio as aioredis

from app.api.deps import get_redis
from app.auth import decode_token
from app.services.session import verify_session, EVENTS_CHANNEL_FMT

router = APIRouter()
logger = logging.getLogger(__name__)

WS_CLOSE_INVALID_TOKEN = 4001
WS_CLOSE_SESSION_REVOKED = 4401


@router.websocket("/ws/user")
async def user_events(
    websocket: WebSocket,
    redis: aioredis.Redis = Depends(get_redis),
):
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=WS_CLOSE_INVALID_TOKEN, reason="Missing token")
        return
    payload = decode_token(token)
    if payload is None or payload.get("type") != "access":
        await websocket.close(code=WS_CLOSE_INVALID_TOKEN, reason="Invalid token")
        return

    user_id = payload.get("sub")
    sid = payload.get("sid")
    if not user_id or not sid:
        await websocket.close(code=WS_CLOSE_INVALID_TOKEN, reason="Invalid token")
        return

    try:
        ok = await verify_session(redis, user_id, sid)
    except Exception:
        await websocket.close(code=1011, reason="service unavailable")
        return
    if not ok:
        await websocket.close(code=WS_CLOSE_SESSION_REVOKED, reason="Session revoked")
        return

    await websocket.accept()
    pubsub = redis.pubsub()
    channel = EVENTS_CHANNEL_FMT.format(user_id=user_id)
    await pubsub.subscribe(channel)

    try:
        while True:
            msg = await pubsub.get_message(
                ignore_subscribe_messages=True, timeout=30.0
            )
            if msg and msg.get("type") == "message":
                data = json.loads(msg["data"])
                if (
                    data.get("type") == "session_revoked"
                    and data.get("sid") == sid
                ):
                    await websocket.send_json(data)
                    await websocket.close(code=WS_CLOSE_SESSION_REVOKED)
                    return
            else:
                await websocket.send_json({"type": "ping"})
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.warning("ws/user error: %s", e)
    finally:
        try:
            await pubsub.unsubscribe(channel)
            await pubsub.aclose()
        except Exception:
            pass
```

- [ ] **Step 4: 挂载路由**

修改 `backend/app/main.py`，新增 import 和挂载：

```python
from app.ws.user import router as ws_user_router
```

在 `app.include_router(ws_router)` 后加：

```python
app.include_router(ws_user_router)
```

- [ ] **Step 5: 运行 WS 测试**

Run:
```bash
cd backend && pytest tests/test_ws_user.py -v
```
Expected: 4 PASS

- [ ] **Step 6: Commit**

```bash
git add backend/app/ws/user.py backend/app/main.py backend/tests/test_ws_user.py
git commit -m "feat: add /ws/user endpoint with session revoke push"
```

---

## Task 9: 任务进度 WS 增加 sid 校验

**Files:**
- Modify: `backend/app/ws/progress.py`

- [ ] **Step 1: 修改 `/ws/tasks/{task_id}` 握手**

将 `backend/app/ws/progress.py` 的 `task_progress` 函数整体替换：

```python
import logging

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect

from app.api.deps import get_redis
from app.auth import decode_token
from app.services.session import verify_session

router = APIRouter()
logger = logging.getLogger(__name__)


@router.websocket("/ws/tasks/{task_id}")
async def task_progress(
    websocket: WebSocket,
    task_id: str,
    redis: aioredis.Redis = Depends(get_redis),
):
    token = websocket.query_params.get("token")
    if not token:
        await websocket.close(code=4001, reason="Missing token")
        return
    payload = decode_token(token)
    if payload is None or payload.get("type") != "access":
        await websocket.close(code=4001, reason="Invalid token")
        return

    user_id = payload.get("sub")
    sid = payload.get("sid")
    if not user_id or not sid:
        await websocket.close(code=4001, reason="Invalid token")
        return
    try:
        ok = await verify_session(redis, user_id, sid)
    except Exception:
        await websocket.close(code=1011, reason="service unavailable")
        return
    if not ok:
        await websocket.close(code=4401, reason="Session revoked")
        return

    await websocket.accept()
    pubsub = redis.pubsub()
    await pubsub.subscribe(f"task:{task_id}:progress")
    try:
        while True:
            message = await pubsub.get_message(
                ignore_subscribe_messages=True, timeout=30.0
            )
            if message and message["type"] == "message":
                await websocket.send_text(message["data"])
            else:
                await websocket.send_json({"type": "ping"})
    except WebSocketDisconnect:
        pass
    except Exception as e:
        logger.warning("ws/tasks error: %s", e)
    finally:
        try:
            await pubsub.unsubscribe(f"task:{task_id}:progress")
            await pubsub.aclose()
        except Exception:
            pass
```

注意：原来为每条 WS 新建独立 redis 连接，改为复用 `get_redis()` 共享连接。`pubsub()` 在共享连接上独立创建 pubsub channel，不影响其他 pubsub。

- [ ] **Step 2: 跑全量后端测试**

Run:
```bash
cd backend && pytest -x
```
Expected: 全部 PASS（无 WS/tasks 专门测试）

- [ ] **Step 3: Commit**

```bash
git add backend/app/ws/progress.py
git commit -m "feat: task progress ws verifies session sid"
```

---

## Task 10: 前端 `lib/auth.ts` — token 存取 + single-flight refresh

**Files:**
- Create: `frontend/src/lib/auth.ts`

- [ ] **Step 1: 创建 `frontend/src/lib/auth.ts`**

```typescript
const ACCESS_KEY = "token";            // 保持与既有代码兼容
const REFRESH_KEY = "refresh_token";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "/api";

export function getAccessToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(ACCESS_KEY);
}

export function getRefreshToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem(REFRESH_KEY);
}

export function setTokens(access: string, refresh: string): void {
  if (typeof window === "undefined") return;
  localStorage.setItem(ACCESS_KEY, access);
  localStorage.setItem(REFRESH_KEY, refresh);
}

export function clearSession(): void {
  if (typeof window === "undefined") return;
  localStorage.removeItem(ACCESS_KEY);
  localStorage.removeItem(REFRESH_KEY);
}

let refreshPromise: Promise<boolean> | null = null;

export function refreshAccessToken(): Promise<boolean> {
  if (refreshPromise) return refreshPromise;
  refreshPromise = (async () => {
    try {
      const refresh = getRefreshToken();
      if (!refresh) return false;
      const res = await fetch(`${API_BASE}/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: refresh }),
      });
      if (!res.ok) return false;
      const data = await res.json();
      setTokens(data.access_token, data.refresh_token);
      return true;
    } catch {
      return false;
    } finally {
      // 允许下次 401 再次触发（例如下次 access 过期）
      setTimeout(() => { refreshPromise = null; }, 0);
    }
  })();
  return refreshPromise;
}
```

- [ ] **Step 2: 类型检查**

Run:
```bash
cd frontend && npx tsc --noEmit
```
Expected: 无报错

- [ ] **Step 3: Commit**

```bash
git add frontend/src/lib/auth.ts
git commit -m "feat(frontend): add auth token helpers with single-flight refresh"
```

---

## Task 11: 前端 `lib/session.ts` — WS 客户端 + triggerRevocation

**Files:**
- Create: `frontend/src/lib/session.ts`

- [ ] **Step 1: 创建 `frontend/src/lib/session.ts`**

```typescript
import { clearSession, getAccessToken, refreshAccessToken } from "./auth";

const WS_BASE =
  process.env.NEXT_PUBLIC_WS_URL ||
  (typeof window !== "undefined"
    ? `${window.location.protocol === "https:" ? "wss" : "ws"}://${window.location.host}`
    : "");

const MAX_BACKOFF_MS = 30_000;
const MAX_RECONNECT_ATTEMPTS = 10;

type RevokedCb = () => void;

let ws: WebSocket | null = null;
let revoked = false;
let attempt = 0;
let stopped = false;
const listeners: Set<RevokedCb> = new Set();

function backoffDelay(n: number): number {
  return Math.min(MAX_BACKOFF_MS, 1000 * Math.pow(2, n));
}

export function onRevoked(cb: RevokedCb): () => void {
  listeners.add(cb);
  return () => listeners.delete(cb);
}

export function triggerRevocation(): void {
  if (revoked) return;
  revoked = true;
  listeners.forEach((cb) => {
    try { cb(); } catch { /* ignore */ }
  });
}

export function connect(): void {
  if (revoked || stopped) return;
  if (typeof window === "undefined") return;
  const token = getAccessToken();
  if (!token) return;
  if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) return;

  const url = `${WS_BASE}/ws/user?token=${encodeURIComponent(token)}`;
  const socket = new WebSocket(url);
  ws = socket;

  socket.onopen = () => {
    attempt = 0;
  };

  socket.onmessage = (ev) => {
    try {
      const data = JSON.parse(ev.data);
      if (data.type === "session_revoked") {
        triggerRevocation();
      }
      // 其他如 ping 忽略
    } catch { /* ignore */ }
  };

  socket.onclose = async (ev) => {
    ws = null;
    if (revoked || stopped) return;
    if (ev.code === 4401) {
      triggerRevocation();
      return;
    }
    if (ev.code === 4001) {
      const ok = await refreshAccessToken();
      if (!ok) {
        triggerRevocation();
        return;
      }
      attempt = 0;
      connect();
      return;
    }
    if (attempt >= MAX_RECONNECT_ATTEMPTS) return;
    const delay = backoffDelay(attempt++);
    setTimeout(connect, delay);
  };
}

export function disconnect(): void {
  stopped = true;
  if (ws) {
    try { ws.close(1000, "client signout"); } catch { /* ignore */ }
    ws = null;
  }
}

export function _resetForTest(): void {
  ws = null;
  revoked = false;
  attempt = 0;
  stopped = false;
  listeners.clear();
}
```

- [ ] **Step 2: 类型检查**

Run:
```bash
cd frontend && npx tsc --noEmit
```
Expected: 无报错

- [ ] **Step 3: Commit**

```bash
git add frontend/src/lib/session.ts
git commit -m "feat(frontend): add /ws/user client with revocation handler"
```

---

## Task 12: 前端 `SessionRevokedModal`

**Files:**
- Create: `frontend/src/components/SessionRevokedModal.tsx`

- [ ] **Step 1: 创建模态组件**

```tsx
"use client";

type Props = {
  open: boolean;
  onConfirm: () => void;
};

export default function SessionRevokedModal({ open, onConfirm }: Props) {
  if (!open) return null;
  return (
    <div
      style={{
        position: "fixed",
        inset: 0,
        background: "rgba(0,0,0,0.6)",
        display: "grid",
        placeItems: "center",
        zIndex: 9999,
      }}
      role="dialog"
      aria-modal="true"
    >
      <div
        className="card"
        style={{
          width: "min(420px, 90vw)",
          padding: 24,
          background: "var(--bg)",
          border: "1px solid var(--border, #333)",
          borderRadius: 10,
        }}
      >
        <div style={{ fontSize: 16, fontWeight: 600, marginBottom: 12 }}>
          您已在另一台设备登录
        </div>
        <div style={{ fontSize: 13, color: "var(--fg-mute)", marginBottom: 20, lineHeight: 1.6 }}>
          为保障账号安全，此设备已下线。请重新登录以继续使用。
        </div>
        <button
          className="btn primary"
          onClick={onConfirm}
          style={{ width: "100%", padding: "10px 12px", fontSize: 13 }}
        >
          重新登录
        </button>
      </div>
    </div>
  );
}
```

- [ ] **Step 2: 类型检查**

Run:
```bash
cd frontend && npx tsc --noEmit
```
Expected: 无报错

- [ ] **Step 3: Commit**

```bash
git add frontend/src/components/SessionRevokedModal.tsx
git commit -m "feat(frontend): add session revoked modal"
```

---

## Task 13: 前端 `SessionWatcher` 挂载

**Files:**
- Create: `frontend/src/components/SessionWatcher.tsx`
- Modify: `frontend/src/app/layout.tsx`

- [ ] **Step 1: 创建 SessionWatcher**

```tsx
"use client";

import { useEffect, useState } from "react";
import { connect, disconnect, onRevoked } from "@/lib/session";
import { clearSession, getAccessToken } from "@/lib/auth";
import SessionRevokedModal from "./SessionRevokedModal";

export default function SessionWatcher() {
  const [showModal, setShowModal] = useState(false);

  useEffect(() => {
    if (typeof window === "undefined") return;
    if (!getAccessToken()) return;
    connect();
    const off = onRevoked(() => setShowModal(true));
    return () => {
      off();
      disconnect();
    };
  }, []);

  return (
    <SessionRevokedModal
      open={showModal}
      onConfirm={() => {
        clearSession();
        window.location.href = "/login";
      }}
    />
  );
}
```

- [ ] **Step 2: 查看当前 layout.tsx**

Run:
```bash
cat frontend/src/app/layout.tsx
```

- [ ] **Step 3: 挂载到 layout 根节点**

在 `frontend/src/app/layout.tsx` 的返回 JSX 里，在 `<body>` 内的顶部渲染 `<SessionWatcher />`。示例（按当前文件结构微调）：

```tsx
import SessionWatcher from "@/components/SessionWatcher";
// ... existing imports

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh">
      <body>
        <SessionWatcher />
        {children}
      </body>
    </html>
  );
}
```

如果现有 layout 已有 body wrapper，只需追加 `<SessionWatcher />` 作为首个子节点即可。

- [ ] **Step 4: 类型检查**

Run:
```bash
cd frontend && npx tsc --noEmit
```
Expected: 无报错

- [ ] **Step 5: Commit**

```bash
git add frontend/src/components/SessionWatcher.tsx frontend/src/app/layout.tsx
git commit -m "feat(frontend): mount SessionWatcher in root layout"
```

---

## Task 14: 前端 `lib/api.ts` 401 分流改造

**Files:**
- Modify: `frontend/src/lib/api.ts`

- [ ] **Step 1: 整体替换 `fetchAPI`**

```typescript
import { getAccessToken, refreshAccessToken, clearSession } from "./auth";
import { triggerRevocation } from "./session";

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "/api";

async function doFetch(path: string, options: RequestInit): Promise<Response> {
  const token = getAccessToken();
  const headers: Record<string, string> = { ...(options.headers as Record<string, string>) };
  if (token) headers["Authorization"] = `Bearer ${token}`;
  if (!(options.body instanceof FormData)) headers["Content-Type"] = "application/json";
  return fetch(`${API_BASE}${path}`, { ...options, headers });
}

async function fetchAPI(path: string, options: RequestInit = {}): Promise<Response> {
  let res = await doFetch(path, options);
  if (res.status !== 401) return res;

  const body = await res.clone().json().catch(() => ({}));
  const detail = (body && body.detail) || "";

  if (detail === "session_revoked") {
    triggerRevocation();
    throw new Error("Session revoked");
  }

  // invalid_token or unspecified 401 → try refresh once
  const ok = await refreshAccessToken();
  if (ok) {
    res = await doFetch(path, options);
    if (res.status !== 401) return res;
    // 二次 401：视作 revoked
  }

  clearSession();
  triggerRevocation();
  throw new Error("Unauthorized");
}

export const api = {
  login: (email: string, password: string) =>
    fetchAPI("/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }),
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
  regenerateChapter: (taskId: string, chapter: number, prompt: string) =>
    fetchAPI(`/tasks/${taskId}/chapters/${chapter}/regenerate`, {
      method: "POST",
      body: JSON.stringify({ prompt }),
    }),
  getModelPlans: () => fetchAPI("/admin/model-plans"),
  getUsers: () => fetchAPI("/admin/users"),
  createUser: (email: string, password: string, role: string) =>
    fetchAPI("/admin/users", { method: "POST", body: JSON.stringify({ email, password, role }) }),
  createModelPlan: (data: Record<string, string>) =>
    fetchAPI("/admin/model-plans", { method: "POST", body: JSON.stringify(data) }),
  restartTask: (taskId: string) =>
    fetchAPI(`/admin/tasks/${taskId}/restart`, { method: "POST" }),
};
```

- [ ] **Step 2: 类型检查**

Run:
```bash
cd frontend && npx tsc --noEmit
```
Expected: 无报错

- [ ] **Step 3: Commit**

```bash
git add frontend/src/lib/api.ts
git commit -m "feat(frontend): api 401 dispatch — session_revoked vs invalid_token"
```

---

## Task 15: 登录页保存 refresh_token

**Files:**
- Modify: `frontend/src/app/login/page.tsx`

- [ ] **Step 1: 替换 handleSubmit 的 token 保存部分**

找到：

```tsx
const data = await res.json();
localStorage.setItem("token", data.access_token);
window.location.href = "/dashboard";
```

替换为：

```tsx
const data = await res.json();
const { setTokens } = await import("@/lib/auth");
setTokens(data.access_token, data.refresh_token);
window.location.href = "/dashboard";
```

（dynamic import 避免 server component 路径污染；若 `login/page.tsx` 已是 `"use client"` 可改成顶层 `import { setTokens } from "@/lib/auth"`。当前文件顶部已有 `"use client"`，直接用顶层 import 更好。）

**改为推荐版**：在文件顶部 import 加一行：

```tsx
import { setTokens } from "@/lib/auth";
```

然后替换内部：

```tsx
const data = await res.json();
setTokens(data.access_token, data.refresh_token);
window.location.href = "/dashboard";
```

- [ ] **Step 2: 类型检查**

Run:
```bash
cd frontend && npx tsc --noEmit
```
Expected: 无报错

- [ ] **Step 3: Commit**

```bash
git add frontend/src/app/login/page.tsx
git commit -m "feat(frontend): store refresh_token on login"
```

---

## Task 16: 后端全量回归 + 手动验证

**Files:** 无（仅验证）

- [ ] **Step 1: 后端全量测试**

Run:
```bash
cd backend && pytest -v
```
Expected: 全部 PASS

- [ ] **Step 2: 启动后端 + Redis + Postgres（docker-compose）**

Run:
```bash
docker-compose up -d
```
Expected: `redis` / `postgres` / `api` 容器全部 running

- [ ] **Step 3: 启动前端 dev server**

Run:
```bash
cd frontend && npm run dev
```

- [ ] **Step 4: 手动验证清单**

用两个浏览器（或一个普通窗口 + 一个隐身窗口）分别做 X、Y 设备。

- [ ] 4.1 X 登录 → X `/dashboard` 能正常看仪表盘
- [ ] 4.2 Y 用**同一账号**登录 → **X 在 1 秒内弹出"您已在另一台设备登录"模态**
- [ ] 4.3 X 模态点"重新登录" → 跳 `/login`，localStorage 的 `token` / `refresh_token` 被清除
- [ ] 4.4 Y 正常工作（列表、任务详情）不受影响
- [ ] 4.5 X 登录 → 在 Y 登录的同时，X 发一个 REST 请求（刷新页面触发）→ X 被引导到登录页
- [ ] 4.6 Y 点右上角 signout → Y 跳登录页；在 X 未登录状态下一切正常
- [ ] 4.7 开 X 的 DevTools Network 面板，拔掉本地网络几秒再恢复 → `/ws/user` 退避重连，不误踢
- [ ] 4.8 `docker-compose restart redis` → 下次 X 的 REST 请求返回 401 `session_revoked`，跳登录

- [ ] **Step 5: 提交手动验证记录（可选）**

若发现回归问题，回到具体 Task 修复；全部通过则：

```bash
git commit --allow-empty -m "test: manual single-session login verification passed"
```

---

## Spec Coverage Check

| Spec 要求 | Task |
|---|---|
| JWT 加 sid | Task 5 |
| Redis 单槽 session key + TTL | Task 3 |
| Pubsub broadcast | Task 4 |
| Login 覆盖 + 广播 old_sid | Task 6 |
| Refresh 校验 sid 保留 sid | Task 6 |
| Signout 撤销 + 广播 | Task 6 |
| `get_current_user` 401 session_revoked | Task 7 |
| 503 session_unavailable（Redis 故障） | Task 6, 7 |
| `/ws/user` 握手校验 + 订阅 | Task 8 |
| `/ws/user` 只 close sid 匹配连接 | Task 8 |
| 任务 WS sid 校验 | Task 9 |
| 前端 token helpers + single-flight refresh | Task 10 |
| 前端 WS 客户端 + close code 分流 | Task 11 |
| triggerRevocation 单一入口 + flag | Task 11 |
| 踢下线模态 | Task 12 |
| SessionWatcher 挂 layout | Task 13 |
| api.ts 401 分流 | Task 14 |
| 登录页存 refresh_token | Task 15 |
| 手动验证清单 | Task 16 |
