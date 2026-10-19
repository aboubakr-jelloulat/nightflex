"""Mailbox recovery with account-serialized replacement and explicit delivery ownership."""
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
    # Same budgets for existing, unknown and passwordless accounts. Persist before delivery.
    await quota(session, "reset-send:" + destination, RESET_SEND_LIMIT, window_seconds=RESET_WINDOW_SECONDS)
    await quota(session, "reset-cooldown:" + destination, 1, window_seconds=RESET_RESEND_SECONDS)
    await session.commit()

    user = await session.scalar(select(User).where(func.lower(User.email) == destination)
                                .with_for_update().execution_options(populate_existing=True))
    if user is None or user.password_hash is None or await has_active_deletion(session, user.id):
        await session.rollback()
        logger.info("password_reset_email status=skipped reason=ineligible")
        return

    token_plain = generate_opaque_token()
    # Do not consume the previous capability until the sender reports acceptance.
    if not await send_password_reset_email(user.email, token_plain):
        await session.rollback()
        return
    await session.execute(update(PasswordResetToken).where(
        PasswordResetToken.user_id == user.id, PasswordResetToken.used.is_(False),
    ).values(used=True))
    issued_at = now()
    session.add(PasswordResetToken(user_id=user.id, token_hash=hash_token(token_plain), created_at=issued_at,
        expires_at=issued_at + timedelta(minutes=settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES)))
    await session.commit()


async def reset_password(session: AsyncSession, token_plain: str, new_password: str) -> bool:
    token = await session.scalar(select(PasswordResetToken).where(
        PasswordResetToken.token_hash == hash_token(token_plain)))
    if token is None or token.used or utc(token.expires_at) <= now():
        return False

    user = await session.scalar(select(User).where(User.id == token.user_id).with_for_update()
                                .execution_options(populate_existing=True))
    if user is None or user.password_hash is None or await has_active_deletion(session, user.id):
        return False
    # The token may have been consumed/replaced while this request waited for the user lock.
    token = await session.scalar(select(PasswordResetToken).where(PasswordResetToken.id == token.id)
                                 .with_for_update().execution_options(populate_existing=True))
    if token is None or token.used or utc(token.expires_at) <= now():
        return False

    # Also reject legacy rows issued before a security change predating this deployment.
    if user.auth_changed_at is not None and utc(token.created_at) <= utc(user.auth_changed_at):
        return False

    user.password_hash = await asyncio.to_thread(hash_password, new_password)
    from src.app.two_factor.two_factor import invalidate
    await invalidate(session, user)
    await session.commit()
    return True
