from src.core.shared.rate_limit import source_limit
from src.app.profile.deletion_state import ACTIVE_DELETION_PHASES, REVOCATION_COMPLETE_PHASES, is_active_deletion
import hmac
from datetime import timedelta, timezone
from uuid import UUID

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from cryptography.fernet import InvalidToken
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.profile import delete_account as deletion
from src.app.oauth import google_credentials
from src.core.browser import browser_security as security
from src.core.auth import session_cookie
from src.core.config import settings
from src.core.infra.database import get_db
from src.core.shared.tokens import generate_opaque_token, hash_token
from src.models.profile.delete_account import AccountDeletion
from src.models.oauth.oauth_link import OAuthLink
from src.models.profile.user import User
from src.routes.profile.profile import get_current_user
from src.app.two_factor import two_factor
from src.schemas.two_factor import SensitiveRequest

router = APIRouter(tags=["account deletion"])
COOKIE = "nightflex_delete_flow"
PATH = "/api/v1"


def origin_check(request):
    if not security.allowed_origin(request):
        raise HTTPException(403, "Invalid deletion request.")


def check_csrf(request):
    browser = request.cookies.get(COOKIE, "")
    supplied = request.headers.get("x-deletion-csrf", "")
    if (
        not 16 <= len(browser) <= 128
        or not supplied.isascii()
        or not hmac.compare_digest(supplied, security.csrf_token("google", "delete:" + browser))
    ):
        raise HTTPException(403, "Invalid deletion request.")


def set_cookie(response, browser):
    response.set_cookie(
        COOKIE,
        browser,
        max_age=600,
        path=PATH,
        httponly=True,
        secure=security.frontend_origin().startswith("https:"),
        samesite="lax",
    )


def clear_cookie(response):
    response.delete_cookie(
        COOKIE, path=PATH, httponly=True, secure=security.frontend_origin().startswith("https:"), samesite="lax"
    )


def matches_browser(request, job):
    browser = request.cookies.get(COOKIE, "")
    return 16 <= len(browser) <= 128 and hmac.compare_digest(hash_token(browser), job.browser_hash)


def expired(job):
    return job.expires_at.replace(tzinfo=timezone.utc) <= deletion.now()


async def google_link(session, user_id):
    return (
        await session.execute(select(OAuthLink).where(OAuthLink.user_id == user_id, OAuthLink.provider == "google"))
    ).scalar_one_or_none()


@router.get("/api/v1/profile/deletion")
async def status(request: Request, user: User = Depends(get_current_user), session: AsyncSession = Depends(get_db)):
    job = (
        await session.execute(select(AccountDeletion).where(AccountDeletion.user_id == user.id))
    ).scalar_one_or_none()
    link = await google_link(session, user.id)
    complete_revocation = bool(job and job.phase in REVOCATION_COMPLETE_PHASES)
    ready = bool(link and link.google_refresh_token)
    if ready:
        try:
            google_credentials.decrypt(link.google_refresh_token)
        except (InvalidToken, UnicodeDecodeError):
            ready = False
    result = {
        "password_setup_required": user.password_hash is None,
        "google_connection_required": bool(link and not ready and not complete_revocation),
        "can_finish": False,
        "can_cancel": False,
        "csrf_token": None,
        "expires_in": 0,
        "phase": job.phase if job and (is_active_deletion(job) or job.phase == "blocked") else None,
        "cleanup_pending": is_active_deletion(job),
    }
    if (
        job
        and job.auth_version == user.auth_version
        and not expired(job)
        and matches_browser(request, job)
        and job.phase in ACTIVE_DELETION_PHASES
    ):
        result.update(
            can_finish=True,
            can_cancel=job.phase == "ready",
            expires_in=max(0, int((job.expires_at.replace(tzinfo=timezone.utc) - deletion.now()).total_seconds())),
            csrf_token=security.csrf_token("google", "delete:" + request.cookies[COOKIE]),
        )
    return result


@router.post("/api/v1/profile/deletion/start", dependencies=[Depends(source_limit)])
async def start(
    payload: SensitiveRequest,
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    origin_check(request)
    await two_factor.verify_sensitive(session, user, payload.password, require_factor=False, allow_deletion=True)
    link = await google_link(session, user.id)
    job = (
        await session.execute(select(AccountDeletion).where(AccountDeletion.user_id == user.id).with_for_update())
    ).scalar_one_or_none()
    resume = job is not None and job.phase in ACTIVE_DELETION_PHASES
    if user.password_hash is None:
        raise HTTPException(
            409, "Set your Nightflex password by signing in with your connected provider before deleting your account."
        )
    if link and not (job and job.phase in REVOCATION_COMPLETE_PHASES):
        if not link.google_refresh_token:
            raise HTTPException(409, "Update your Google connection from your profile before deleting your account.")
        try:
            google_credentials.decrypt(link.google_refresh_token)
        except (InvalidToken, UnicodeDecodeError):
            raise HTTPException(
                409, "Update your Google connection from your profile before deleting your account."
            ) from None
    browser = generate_opaque_token()
    if job is None:
        job = AccountDeletion(user_id=user.id)
        session.add(job)
    job.browser_hash = hash_token(browser)
    job.expires_at = deletion.now() + timedelta(minutes=10)
    job.auth_version = user.auth_version
    if not resume:
        job.phase = "ready"
    await session.commit()
    set_cookie(response, browser)
    return {"csrf_token": security.csrf_token("google", "delete:" + browser)}


@router.post("/api/v1/profile/deletion/finish", status_code=204, dependencies=[Depends(source_limit)])
async def finish(
    request: Request,
    response: Response,
    user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
):
    origin_check(request)
    job = await deletion.locked_job(session, user.id)
    if (
        job is None
        or job.auth_version != user.auth_version
        or expired(job)
        or not matches_browser(request, job)
        or job.phase not in ACTIVE_DELETION_PHASES
    ):
        raise HTTPException(410, "Deletion verification expired or was not completed. Please verify again.")
    check_csrf(request)
    await deletion.finalize(session, user, job)
    clear_cookie(response)
    session_cookie.clear_cookie(response)


@router.post("/api/v1/profile/deletion/cancel", status_code=204, dependencies=[Depends(source_limit)])
async def cancel(request: Request, user: User = Depends(get_current_user), session: AsyncSession = Depends(get_db)):
    origin_check(request)
    check_csrf(request)
    job = await deletion.locked_job(session, user.id)
    if job is None:
        return
    if not matches_browser(request, job):
        raise HTTPException(403, "Invalid deletion request.")
    if job.phase != "ready":
        raise HTTPException(409, "Cleanup has already started and cannot be cancelled. Retry the remaining cleanup.")
    await session.delete(job)
    await session.commit()


@router.post("/internal/deletion/validate")
async def validate_cleanup(request: Request, session: AsyncSession = Depends(get_db)):
    try:
        token = request.headers.get("authorization", "").removeprefix("Bearer ")
        claims = jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[settings.JWT_ALGORITHM],
            issuer=settings.JWT_ISSUER,
            audience="social-account-deletion",
            options={"require": ["exp", "sub", "jti"]},
        )
        user_id, job_id = UUID(claims["sub"]), UUID(claims["jti"])
    except (jwt.PyJWTError, ValueError, KeyError):
        raise HTTPException(401, "Invalid cleanup authorization.") from None
    job = (
        await session.execute(
            select(AccountDeletion.id).where(
                AccountDeletion.id == job_id, AccountDeletion.user_id == user_id, AccountDeletion.phase == "deleting"
            )
        )
    ).first()
    if not job:
        raise HTTPException(403, "Cleanup not authorized.")
    return {"user_id": str(user_id)}
