from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings
from src.core.security import (
    create_access_token,
    generate_opaque_token,
    hash_password,
    hash_token,
    verify_password,
)
from src.models.refresh_token import RefreshToken
from src.models.user import User
from src.schemas.auth import RegisterRequest, LoginRequest, TokenResponse


async def issue_token_pair(session: AsyncSession, user: User) -> TokenResponse:
    access_token = create_access_token(subject=str(user.id))

    refresh_plain = generate_opaque_token()
    refresh_expires_at = datetime.now(timezone.utc) + timedelta(
        days=settings.REFRESH_TOKEN_EXPIRE_DAYS
    )
    session.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(refresh_plain),
            expires_at=refresh_expires_at,
        )
    )
    await session.commit()
    return TokenResponse(access_token=access_token, refresh_token=refresh_plain)


async def register(session: AsyncSession, payload: RegisterRequest) -> TokenResponse:
    user = User(
        email=str(payload.email),
        username=payload.username,
        first_name=payload.first_name,
        last_name=payload.last_name,
        password_hash=hash_password(payload.password),
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return await issue_token_pair(session, user)


async def revoke_refresh_token(session: AsyncSession, refresh_plain: str) -> bool:
    result = await session.execute(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(refresh_plain))
    )
    token = result.scalar_one_or_none()
    if token is None or token.revoked:
        return False
    if token.expires_at.replace(tzinfo=timezone.utc) < datetime.now(timezone.utc):
        return False
    token.revoked = True
    await session.commit()
    return True


async def rotate_refresh_token(session: AsyncSession, refresh_plain: str) -> TokenResponse | None:
    result = await session.execute(
        select(RefreshToken).where(RefreshToken.token_hash == hash_token(refresh_plain))
    )
    token = result.scalar_one_or_none()
    if token is None or token.revoked:
        return None
    if token.expires_at.replace(tzinfo=timezone.utc) < datetime.now(timezone.utc):
        return None
    user_result = await session.execute(select(User).where(User.id == token.user_id))
    user = user_result.scalar_one_or_none()
    token.expires_at = datetime.now(timezone.utc) + timedelta(seconds=30)
    await session.commit()
    if user is None:
        return None
    return await issue_token_pair(session, user)


async def authenticate(session: AsyncSession, payload: LoginRequest) -> User | None:
    result = await session.execute(select(User).where(User.username == payload.username))
    user = result.scalar_one_or_none()
    if user is None or user.password_hash is None:
        return None
    if not verify_password(payload.password, user.password_hash):
        return None
    return user