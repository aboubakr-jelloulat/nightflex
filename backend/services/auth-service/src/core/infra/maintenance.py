
import asyncio
import logging

from sqlalchemy import delete, exists, func, or_, select, tuple_
from sqlalchemy.orm import aliased

from src.core.infra.database import AsyncSessionLocal
from src.core.shared.clock import now
from src.models.auth.pending_registration import PendingRegistration
from src.models.auth.password_reset_token import PasswordResetToken
from src.models.auth.refresh_token import RefreshToken
from src.models.oauth.deleted_oauth_identity import DeletedOAuthIdentity
from src.models.oauth.oauth_login_attempt import OAuthLoginAttempt
from src.models.two_factor_operation import AuthenticationThrottle, TwoFactorOperation

INTERVAL_SECONDS = 300
BATCH_SIZE = 100
LOCK_ID = 0x4E464155
logger = logging.getLogger("uvicorn.error").getChild(__name__)


async def cleanup_expired(session, *, at=None, batch_size=BATCH_SIZE):

    if batch_size < 1:
        raise ValueError("Cleanup batch_size must be positive")
    if not await session.scalar(select(func.pg_try_advisory_xact_lock(LOCK_ID))):
        return {}
    at = at or now()
    family = aliased(RefreshToken)
    live_family = exists(
        select(family.id).where(
            family.user_id == RefreshToken.user_id,
            family.family_id == RefreshToken.family_id,
            or_(family.expires_at > at, family.absolute_expires_at > at),
        ).correlate(RefreshToken)
    )
    counts = {}
    for model, keys, eligible in (
        (RefreshToken, (RefreshToken.id,),
         (RefreshToken.expires_at <= at) & (RefreshToken.absolute_expires_at <= at) & ~live_family),
        (PasswordResetToken, (PasswordResetToken.id,), PasswordResetToken.expires_at <= at),
        (PendingRegistration, (PendingRegistration.id,), PendingRegistration.expires_at <= at),
        (OAuthLoginAttempt, (OAuthLoginAttempt.id,), OAuthLoginAttempt.expires_at <= at),
        (TwoFactorOperation, (TwoFactorOperation.id,), TwoFactorOperation.expires_at <= at),
        (AuthenticationThrottle, (AuthenticationThrottle.key,), AuthenticationThrottle.expires_at <= at),
        (DeletedOAuthIdentity, (DeletedOAuthIdentity.provider, DeletedOAuthIdentity.subject_hash),
         DeletedOAuthIdentity.expires_at <= at),
    ):
        expired = (
            select(*keys).where(eligible).order_by(model.expires_at, *keys)
            .limit(batch_size).with_for_update(skip_locked=True)
        )
        key = keys[0] if len(keys) == 1 else tuple_(*keys)
        result = await session.execute(delete(model).where(key.in_(expired)).returning(*keys))
        counts[model.__tablename__] = len(result.all())
    return counts


async def cleanup_once():
    async with AsyncSessionLocal.begin() as session:
        return await cleanup_expired(session)


async def maintenance_loop():

    while True:
        await asyncio.sleep(INTERVAL_SECONDS)
        try:
            await cleanup_once()
        except Exception as exc:

            logger.warning("auth_maintenance status=failed error=%s", type(exc).__name__)
