import asyncio
import logging
from datetime import timedelta

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.profile.deletion_state import has_active_deletion
from src.core.config import settings
from src.core.infra.mailer import send_password_reset_email
from src.core.shared.rate_limit import quota
from src.core.shared.tokens import generate_opaque_token, hash_token
from src.core.auth.passwords import hash_password
from src.core.shared.clock import now, utc
from src.models.auth.password_reset_token import PasswordResetToken
from src.models.profile.user import User

logger = logging.getLogger("uvicorn.error").getChild(__name__)
RESET_SEND_LIMIT = 5
RESET_WINDOW_SECONDS = 900
RESET_RESEND_SECONDS = 60
RESET_SUBMISSION_LIMIT = 30


async def create_password_reset_token(session: AsyncSession, email: str) -> None:
    destination = email.strip().lower()
    await quota(session, "reset-send:" + destination, RESET_SEND_LIMIT, window_seconds=RESET_WINDOW_SECONDS)
    await quota(session, "reset-cooldown:" + destination, 1, window_seconds=RESET_RESEND_SECONDS)
    await session.commit()
    user = await session.scalar(
        select(User)
        .where(func.lower(User.email) == destination)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if user is None or user.password_hash is None or await has_active_deletion(session, user.id):
        await session.rollback()
        logger.info("password_reset_email status=skipped reason=ineligible")
        return
    token_plain = generate_opaque_token()
    if not await send_password_reset_email(user.email, token_plain):
        await session.rollback()
        return
    await session.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used.is_(False))
        .values(used=True)
    )
    issued_at = now()
    session.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(token_plain),
            created_at=issued_at,
            expires_at=issued_at + timedelta(minutes=settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES),
        )
    )
    await session.commit()


def reset_token_valid(token: PasswordResetToken | None, user: User | None = None) -> bool:
    if token is None or token.used or utc(token.expires_at) <= now():
        return False
    if user is not None and user.auth_changed_at is not None:
        return utc(token.created_at) > utc(user.auth_changed_at)
    return True


async def validate_reset_token(session: AsyncSession, token_plain: str) -> bool:
    token = await session.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(token_plain))
    )
    if not reset_token_valid(token):
        return False
    user = await session.scalar(select(User).where(User.id == token.user_id))
    if user is None or user.password_hash is None or await has_active_deletion(session, user.id):
        return False
    return reset_token_valid(token, user)


async def reset_password(session: AsyncSession, token_plain: str, new_password: str) -> bool:
    token = await session.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(token_plain))
    )
    if not reset_token_valid(token):
        return False
    user = await session.scalar(
        select(User).where(User.id == token.user_id).with_for_update().execution_options(populate_existing=True)
    )
    if user is None or user.password_hash is None or await has_active_deletion(session, user.id):
        return False
    token = await session.scalar(
        select(PasswordResetToken)
        .where(PasswordResetToken.id == token.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not reset_token_valid(token, user):
        return False
    user.password_hash = await asyncio.to_thread(hash_password, new_password)
    from src.app.two_factor.two_factor import invalidate
    await invalidate(session, user)
    await session.commit()
    return True
