"""Password-confirmed deletion with durable provider revocation and cleanup progress."""
from src.app.deletion_state import REVOCATION_COMPLETE_PHASES
from datetime import datetime, timedelta, timezone

import httpx
import jwt
from cryptography.fernet import InvalidToken
from src.app import google_credentials
from fastapi import HTTPException
from sqlalchemy import delete, func, or_, select

from src.core.config import settings
from src.core.security import hash_token
from src.models.deleted_google_identity import DeletedGoogleIdentity
from src.models.account_deletion import AccountDeletion
from src.models.google_login_attempt import GoogleLoginAttempt
from src.models.fortytwo_login_attempt import FortyTwoLoginAttempt
from src.models.deleted_fortytwo_identity import DeletedFortyTwoIdentity
from src.models.oauth_link import OAuthLink
from src.models.user import User
from src.models.refresh_token import RefreshToken
from src.models.password_reset_token import PasswordResetToken
from src.models.two_factor_recovery_code import TwoFactorRecoveryCode


def now():
    return datetime.now(timezone.utc)


class RevocationUnconfirmed(Exception):
    """Google rejected the credential; permission revocation is not proven."""


async def revoke_google(token: str):
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.post("https://oauth2.googleapis.com/revoke", data={"token": token})
    # An invalid token does not prove that the Google grant was revoked.
    if response.status_code == 400:
        try:
            if response.json().get("error") == "invalid_token":
                raise RevocationUnconfirmed()
        except (ValueError, AttributeError):
            pass
    response.raise_for_status()


async def purge_social(job):
    token = jwt.encode({"sub": str(job.user_id), "jti": str(job.id),
        "iss": settings.JWT_ISSUER, "aud": "social-account-deletion",
        "iat": now(), "exp": now() + timedelta(minutes=1)},
        settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.delete(settings.SOCIAL_SERVICE_URL.rstrip("/") + "/internal/account-data/" + str(job.user_id),
            headers={"Authorization": "Bearer " + token})
        response.raise_for_status()


async def locked_job(session, user_id):
    # Starts, callbacks and finishers use the same owner-before-job lock order.
    owner = (await session.execute(select(User.id).where(User.id == user_id).with_for_update())).first()
    if owner is None:
        return None
    return (await session.execute(select(AccountDeletion).where(AccountDeletion.user_id == user_id)
            .with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()


async def finalize(session, user, job):
    # Progress is durable so a cleanup retry never repeats confirmed revocation.
    if job.phase in {"ready", "revoking"}:
        job.phase = "revoking"
        await session.commit()
        job = await locked_job(session, user.id)
        if job is None:
            return
        # Another finisher may have advanced while this request waited for the lock.
        if job.phase in {"ready", "revoking"}:
            link = (await session.execute(select(OAuthLink).where(OAuthLink.user_id == user.id,
                                    OAuthLink.provider == "google"))).scalar_one_or_none()
            if link:
                try:
                    if not link.google_refresh_token:
                        raise RevocationUnconfirmed()
                    token = google_credentials.decrypt(link.google_refresh_token)
                    await revoke_google(token)
                except (RevocationUnconfirmed, InvalidToken, UnicodeDecodeError):
                    link.google_refresh_token = None
                    job.phase = "blocked"
                    await session.commit()
                    raise HTTPException(409, "Google disconnection could not be confirmed. Update your Google connection from your profile, then retry deletion.") from None
                except httpx.HTTPError:
                    await session.rollback()
                    raise HTTPException(503, "Google disconnection is temporarily unavailable. Retry deletion; your account has not been deleted.") from None
                link.google_refresh_token = None
            job.phase = "revoked"
            await session.commit()
            job = await locked_job(session, user.id)
            if job is None:
                return
    if job.phase not in REVOCATION_COMPLETE_PHASES:
        raise HTTPException(409, "Deletion cannot continue. Please check your Google connection and retry.")
    job.phase = "deleting"
    await session.commit()
    job = await locked_job(session, user.id)
    if job is None:
        return
    try:
        await purge_social(job)
    except httpx.HTTPError:
        await session.rollback()
        raise HTTPException(503, "Account cleanup is incomplete. Please retry deletion; your account has not been fully deleted.") from None
    subjects = (await session.execute(select(OAuthLink.provider_user_id).where(
        OAuthLink.user_id == user.id, OAuthLink.provider == "google"))).scalars().all()
    for subject in subjects:
        marker = await session.get(DeletedGoogleIdentity, hash_token(subject))
        if marker is None:
            marker = DeletedGoogleIdentity(subject_hash=hash_token(subject))
            session.add(marker)
        marker.deleted_at = now()
        marker.expires_at = now() + timedelta(minutes=20)
    # Remove attempts by email and linked Google subject so stale handoffs cannot recreate this account.
    subs = select(OAuthLink.provider_user_id).where(OAuthLink.user_id == user.id, OAuthLink.provider == "google")
    await session.execute(delete(GoogleLoginAttempt).where(or_(
        func.lower(GoogleLoginAttempt.email) == user.email.lower(), GoogleLoginAttempt.google_sub.in_(subs))))
    subjects42 = (await session.execute(select(OAuthLink.provider_user_id).where(
        OAuthLink.user_id == user.id, OAuthLink.provider == "42"))).scalars().all()
    for subject in subjects42:
        marker = await session.get(DeletedFortyTwoIdentity, hash_token(subject))
        if marker is None:
            marker = DeletedFortyTwoIdentity(subject_hash=hash_token(subject))
            session.add(marker)
        marker.deleted_at = now()
        marker.expires_at = now() + timedelta(minutes=20)
    await session.execute(delete(FortyTwoLoginAttempt).where(or_(
        func.lower(FortyTwoLoginAttempt.email) == user.email.lower(), FortyTwoLoginAttempt.subject.in_(subjects42))))
    for model in (RefreshToken, PasswordResetToken, TwoFactorRecoveryCode, OAuthLink, AccountDeletion):
        await session.execute(delete(model).where(model.user_id == user.id))
    await session.execute(delete(User).where(User.id == user.id))
    await session.commit()


async def invalidated_google_attempt(session, subject, started_at):
    marker = await session.get(DeletedGoogleIdentity, hash_token(subject))
    return bool(marker and marker.expires_at.replace(tzinfo=timezone.utc) > now()
                and started_at.replace(tzinfo=timezone.utc) <= marker.deleted_at.replace(tzinfo=timezone.utc))


async def invalidated_fortytwo_attempt(session, subject, started_at):
    marker = await session.get(DeletedFortyTwoIdentity, hash_token(subject))
    return bool(marker and marker.expires_at.replace(tzinfo=timezone.utc) > now()
                and started_at.replace(tzinfo=timezone.utc) <= marker.deleted_at.replace(tzinfo=timezone.utc))
