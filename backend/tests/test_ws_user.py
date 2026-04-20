import asyncio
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


def test_ws_user_invalid_token(setup):
    with TestClient(app) as c:
        with pytest.raises(Exception):
            with c.websocket_connect("/ws/user?token=garbage"):
                pass


@pytest.mark.asyncio
async def test_ws_user_revoked_session_on_handshake(setup):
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
            # 给 WS accept + pubsub subscribe 一些时间
            await asyncio.sleep(0.2)
            await revoke_session(fake_redis, user_id)
            # 收到广播帧（忽略可能先到的 ping 帧）
            for _ in range(5):
                frame = ws.receive_json()
                if frame.get("type") == "session_revoked":
                    assert frame["sid"] == sid
                    return
            raise AssertionError("did not receive session_revoked frame")
