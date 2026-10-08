from datetime import datetime, timedelta, timezone
import logging

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings
from src.core.email import send_password_reset_email
from src.core.security import generate_opaque_token, hash_password, hash_token
from src.models.password_reset_token import PasswordResetToken
from src.models.refresh_token import RefreshToken
from src.models.user import User

logger = logging.getLogger("uvicorn.error").getChild(__name__)


async def revoke_all_refresh_tokens(session: AsyncSession, user_id) -> None:
    await session.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked.is_(False))
        .values(revoked=True)
    )


async def create_password_reset_token(session: AsyncSession, email: str) -> None:
    result = await session.execute(select(User).where(User.email == email))
    user = result.scalar_one_or_none()

    token_plain = generate_opaque_token()

    if user is None:
        logger.info("password_reset_email status=skipped reason=unregistered_address")
        return
    if user.password_hash is None:
        logger.info("password_reset_email status=skipped reason=external_sign_in")
        return

    await session.execute(
        update(PasswordResetToken)
        .where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used.is_(False),
        )
        .values(used=True)
    )

    session.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(token_plain),
            expires_at=datetime.now(timezone.utc)
            + timedelta(minutes=settings.PASSWORD_RESET_TOKEN_EXPIRE_MINUTES),
        )
    )
    await session.commit()
    await send_password_reset_email(user.email, token_plain)


async def reset_password(session: AsyncSession, token_plain: str, new_password: str) -> bool:
    result = await session.execute(
        select(PasswordResetToken).where(
            PasswordResetToken.token_hash == hash_token(token_plain)
        )
    )
    token = result.scalar_one_or_none()
    if token is None or token.used:
        return False
    if token.expires_at.replace(tzinfo=timezone.utc) < datetime.now(timezone.utc):
        return False

    user_result = await session.execute(select(User).where(User.id == token.user_id).with_for_update()
                                        .execution_options(populate_existing=True))
    user = user_result.scalar_one_or_none()
    if user is None or user.password_hash is None:
        return False

    token = (await session.execute(select(PasswordResetToken).where(PasswordResetToken.id == token.id)
             .with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()
    if token is None or token.used or token.expires_at.replace(tzinfo=timezone.utc) <= datetime.now(timezone.utc):
        return False

    user.password_hash = hash_password(new_password)
    token.used = True
    from src.app.two_factor import invalidate
    await invalidate(session, user)
    await session.commit()
    return True
