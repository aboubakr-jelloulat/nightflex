from src.app.profile.deletion_state import REVOCATION_COMPLETE_PHASES
from datetime import datetime, timedelta, timezone
from uuid import uuid4
from src.core.shared.external_work import external_work

import httpx
import jwt
from cryptography.fernet import InvalidToken
from src.app.oauth import google_credentials
from fastapi import HTTPException
from sqlalchemy import delete, func, or_, select

from src.core.config import settings
from src.core.shared.tokens import hash_token
from src.models.profile.delete_account import AccountDeletion
from src.models.oauth.oauth_link import OAuthLink
from src.models.oauth.oauth_login_attempt import OAuthLoginAttempt
from src.models.oauth.deleted_oauth_identity import DeletedOAuthIdentity
from src.models.profile.user import User
from src.models.auth.refresh_token import RefreshToken
from src.models.auth.password_reset_token import PasswordResetToken
from src.models.two_factor_operation import TwoFactorOperation


def now():
    return datetime.now(timezone.utc)


class RevocationUnconfirmed(Exception):
    pass


async def revoke_google(token: str):
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.post("https://oauth2.googleapis.com/revoke", data={"token": token})
    if response.status_code == 400:
        try:
            if response.json().get("error") == "invalid_token":
                raise RevocationUnconfirmed()
        except (ValueError, AttributeError):
            pass
    response.raise_for_status()


async def purge_social(job):
    token = jwt.encode(
        {
            "sub": str(job.user_id),
            "jti": str(job.id),
            "iss": settings.JWT_ISSUER,
            "aud": "social-account-deletion",
            "iat": now(),
            "exp": now() + timedelta(minutes=1),
        },
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.delete(
            settings.SOCIAL_SERVICE_URL.rstrip("/") + "/internal/account-data/" + str(job.user_id),
            headers={"Authorization": "Bearer " + token},
        )
        response.raise_for_status()


async def locked_job(session, user_id):
    owner = (
        await session.execute(
            select(User).where(User.id == user_id).with_for_update().execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if owner is None:
        return None
    job = (
        await session.execute(
            select(AccountDeletion)
            .where(AccountDeletion.user_id == user_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if job is not None and job.auth_version != owner.auth_version:
        raise HTTPException(409, "Account security changed. Verify deletion again.")
    return job


async def finalize(session, user, job):
    user_id, job_id = user.id, job.id
    if job.worker_expires_at and job.worker_expires_at.replace(tzinfo=timezone.utc) > now():
        raise HTTPException(409, "Account cleanup is already running. Please retry shortly.", headers={"Retry-After": "5"})
    worker_id = str(uuid4())
    job.worker_id = worker_id
    job.worker_expires_at = now() + timedelta(seconds=120)

    async def resume():
        current = await locked_job(session, user_id)
        if (
            current is None or current.id != job_id or current.worker_id != worker_id
            or current.worker_expires_at is None
            or current.worker_expires_at.replace(tzinfo=timezone.utc) <= now()
        ):
            raise HTTPException(409, "Account cleanup changed. Please reload your profile.")
        return current

    if job.phase in {"ready", "revoking"}:
        job.phase = "revoking"
        await session.commit()
        job = await resume()
        if job.phase in {"ready", "revoking"}:
            link = (
                await session.execute(
                    select(OAuthLink).where(OAuthLink.user_id == user.id, OAuthLink.provider == "google")
                )
            ).scalar_one_or_none()
            if link:
                try:
                    if not link.google_refresh_token:
                        raise RevocationUnconfirmed()
                    token = google_credentials.decrypt(link.google_refresh_token)
                    job.worker_expires_at = now() + timedelta(seconds=120)
                    await session.commit()
                    async with external_work(20):
                        await revoke_google(token)
                    job = await resume()
                except (RevocationUnconfirmed, InvalidToken, UnicodeDecodeError):
                    job = await resume()
                    link.google_refresh_token = None
                    job.phase = "blocked"
                    job.worker_id = None
                    job.worker_expires_at = None
                    await session.commit()
                    raise HTTPException(
                        409,
                        "Google disconnection could not be confirmed. Update your Google connection from your profile, then retry deletion.",
                    ) from None
                except (httpx.HTTPError, OSError):
                    job = await resume()
                    job.worker_id = None
                    job.worker_expires_at = None
                    await session.commit()
                    raise HTTPException(
                        503,
                        "Google disconnection is temporarily unavailable. Retry deletion; your account has not been deleted.",
                    ) from None
                link.google_refresh_token = None
            job.phase = "revoked"
            await session.commit()
            job = await resume()
    if job.phase not in REVOCATION_COMPLETE_PHASES:
        raise HTTPException(409, "Deletion cannot continue. Please check your Google connection and retry.")
    job.phase = "deleting"
    job.worker_expires_at = now() + timedelta(seconds=120)
    await session.commit()
    try:
        async with external_work(25):
            await purge_social(job)
    except (httpx.HTTPError, OSError):
        job = await resume()
        job.worker_id = None
        job.worker_expires_at = None
        await session.commit()
        raise HTTPException(
            503, "Account cleanup is incomplete. Please retry deletion; your account has not been fully deleted."
        ) from None
    job = await resume()
    links = (await session.execute(select(OAuthLink).where(OAuthLink.user_id == user.id))).scalars().all()
    conditions = [func.lower(OAuthLoginAttempt.email) == user.email.lower()]
    for link in links:
        key = {"provider": link.provider, "subject_hash": hash_token(link.provider_user_id)}
        marker = await session.get(DeletedOAuthIdentity, key)
        if marker is None:
            marker = DeletedOAuthIdentity(**key)
            session.add(marker)
        marker.deleted_at = now()
        marker.expires_at = now() + timedelta(minutes=20)
        conditions.append(
            (OAuthLoginAttempt.provider == link.provider) & (OAuthLoginAttempt.subject == link.provider_user_id)
        )
    await session.execute(delete(OAuthLoginAttempt).where(or_(*conditions)))
    for model in (TwoFactorOperation, RefreshToken, PasswordResetToken, OAuthLink, AccountDeletion):
        await session.execute(delete(model).where(model.user_id == user.id))
    await session.execute(delete(User).where(User.id == user.id))
    await session.commit()


async def invalidated_oauth_attempt(session, provider, subject, started_at):
    marker = await session.get(DeletedOAuthIdentity, {"provider": provider, "subject_hash": hash_token(subject)})
    return bool(
        marker
        and marker.expires_at.replace(tzinfo=timezone.utc) > now()
        and started_at.replace(tzinfo=timezone.utc) <= marker.deleted_at.replace(tzinfo=timezone.utc)
    )
