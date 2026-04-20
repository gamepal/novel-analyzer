from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
import redis.asyncio as aioredis

from app.api.deps import get_current_user, get_db, get_redis
from app.auth import create_access_token, create_refresh_token, decode_token, verify_password
from app.config import settings
from app.models.user import User
from app.schemas.auth import LoginRequest, RefreshRequest, TokenResponse
from app.services.session import (
    broadcast_revoke,
    create_session_with_old_sid,
    revoke_session,
    verify_session,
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
