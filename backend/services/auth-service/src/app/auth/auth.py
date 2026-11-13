from dataclasses import dataclass
from datetime import datetime, timedelta
from uuid import UUID, uuid4
import asyncio

from sqlalchemy import select, update, func
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings
from src.core.auth.passwords import DUMMY_PASSWORD_HASH, hash_password, password_needs_rehash, verify_password
from src.core.auth.access_tokens import current_authentication, AUTHENTICATION_METHODS, create_access_token
from src.core.shared.tokens import generate_opaque_token, hash_token
from src.core.shared.clock import now, utc
from src.models.auth.refresh_token import RefreshToken
from src.models.profile.user import User
from src.schemas.auth.auth import LoginRequest, TokenResponse


@dataclass(frozen=True)
class IssuedSession:
    access_token: str
    refresh_token: str
    absolute_expires_at: datetime

    def public_response(self) -> TokenResponse:
        return TokenResponse(access_token=self.access_token)


@dataclass(frozen=True)
class Authentication:
    user_id: object
    auth_version: int
    methods: tuple[str, ...]
    authenticated_at: datetime
    absolute_expires_at: datetime
    family_id: object

    @classmethod
    def fresh(cls, user, methods, authenticated_at=None):
        at = authenticated_at or now()
        return cls(
            user.id,
            user.auth_version,
            tuple(methods),
            at,
            at + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS),
            uuid4(),
        )


async def issue_token_pair(session: AsyncSession, user: User, authentication: Authentication) -> IssuedSession:
    if (
        authentication.user_id != user.id
        or authentication.auth_version != user.auth_version
        or not authentication.methods
        or utc(authentication.absolute_expires_at) <= now()
        or (user.is_2fa_enabled and not {"email_code", "2fa_setup"}.intersection(authentication.methods))
    ):
        raise ValueError("Incomplete or stale authentication")
    access_token = create_access_token(
        subject=str(user.id),
        extra_claims={
            "ver": user.auth_version,
            "amr": list(authentication.methods),
            "auth_time": int(utc(authentication.authenticated_at).timestamp()),
            "sid": str(authentication.family_id),
        },
        absolute_expiry=authentication.absolute_expires_at,
    )
    plain = generate_opaque_token()
    session.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(plain),
            expires_at=authentication.absolute_expires_at,
            absolute_expires_at=authentication.absolute_expires_at,
            family_id=authentication.family_id,
            auth_version=user.auth_version,
            authenticated_at=authentication.authenticated_at,
            methods=",".join(authentication.methods),
        )
    )
    await session.flush()
    return IssuedSession(access_token, plain, authentication.absolute_expires_at)


async def locked_refresh(session, plain):
    token = (
        await session.execute(select(RefreshToken).where(RefreshToken.token_hash == hash_token(plain)))
    ).scalar_one_or_none()
    if token is None:
        return None, None
    user = (
        await session.execute(
            select(User).where(User.id == token.user_id).with_for_update().execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    token = (
        await session.execute(
            select(RefreshToken)
            .where(RefreshToken.id == token.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    return user, token


async def active_authentication(session, user, claims) -> bool:
    if not current_authentication(user, claims):
        return False
    at = now()
    return bool(
        await session.scalar(
            select(
                select(RefreshToken.id)
                .where(
                    RefreshToken.user_id == user.id,
                    RefreshToken.family_id == UUID(claims["sid"]),
                    RefreshToken.auth_version == user.auth_version,
                    RefreshToken.revoked.is_(False),
                    RefreshToken.expires_at > at,
                    RefreshToken.absolute_expires_at > at,
                )
                .exists()
            )
        )
    )


async def revoke_family(session, user_id, family_id):
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.user_id == user_id)
        .values(revoked=True)
    )


async def revoke_refresh_token(session: AsyncSession, refresh_plain: str) -> bool:
    user, token = await locked_refresh(session, refresh_plain)
    if user is None or token is None or token.family_id is None:
        return False
    await revoke_family(session, user.id, token.family_id)
    await session.commit()
    return True


async def rotate_refresh_token(session: AsyncSession, refresh_plain: str) -> IssuedSession | None:
    user, token = await locked_refresh(session, refresh_plain)
    if user is None or token is None or token.family_id is None:
        return None
    if token.revoked:
        await revoke_family(session, user.id, token.family_id)
        await session.commit()
        return None
    if (
        utc(token.expires_at) <= now()
        or token.absolute_expires_at is None
        or utc(token.absolute_expires_at) <= now()
        or token.auth_version != user.auth_version
        or token.authenticated_at is None
        or not token.methods
    ):
        return None
    from src.app.profile.deletion_state import has_active_deletion
    if await has_active_deletion(session, user.id):
        return None
    context = Authentication(
        user.id,
        user.auth_version,
        tuple(token.methods.split(",")),
        utc(token.authenticated_at),
        utc(token.absolute_expires_at),
        token.family_id,
    )
    if (
        not set(context.methods) <= AUTHENTICATION_METHODS
        or not {"pwd", "oauth:google", "oauth:facebook", "oauth:42"}.intersection(context.methods)
        or (user.is_2fa_enabled and not {"email_code", "2fa_setup"}.intersection(context.methods))
    ):
        return None
    token.revoked = True
    tokens = await issue_token_pair(session, user, context)
    await session.commit()
    return tokens


async def authenticate(session: AsyncSession, payload: LoginRequest) -> User | None:
    identity = (
        func.lower(User.email) == payload.identifier
        if "@" in payload.identifier
        else User.username == payload.identifier
    )
    user = (await session.execute(select(User).where(identity))).scalar_one_or_none()
    encoded = user.password_hash if user is not None and user.password_hash else DUMMY_PASSWORD_HASH
    user_id = user.id if user is not None else None
    await session.commit()
    valid = await asyncio.to_thread(verify_password, payload.password, encoded)
    if user_id is None or not valid:
        return None
    replacement = await asyncio.to_thread(hash_password, payload.password) if password_needs_rehash(encoded) else None
    user = (
        await session.execute(
            select(User).where(identity, User.id == user_id).with_for_update().execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if user is None or user.password_hash != encoded:
        return None
    if replacement is not None:
        user.password_hash = replacement
    return user
