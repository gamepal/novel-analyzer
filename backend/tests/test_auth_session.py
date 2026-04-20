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

    r = await client.get("/api/tasks", headers={"Authorization": f"Bearer {token_a}"})
    assert r.status_code == 401
    assert r.json()["detail"] == "session_revoked"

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
