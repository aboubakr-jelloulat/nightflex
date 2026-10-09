from src.app.deletion_state import ACTIVE_DELETION_PHASES, REVOCATION_COMPLETE_PHASES
import hmac
from datetime import timedelta, timezone
from uuid import UUID

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from cryptography.fernet import InvalidToken
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app import account_deletion as deletion, google_credentials
from src.app.oauth import security
from src.app.oauth.providers import PROVIDERS
from src.core.config import settings
from src.core.database import get_db
from src.core.security import generate_opaque_token, hash_token
from src.models.account_deletion import AccountDeletion
from src.models.oauth_link import OAuthLink
from src.models.user import User
from src.routes.profile import get_current_user
from src.app import two_factor
from src.schemas.two_factor import Proof

router = APIRouter(tags=["account deletion"])
COOKIE = "nightflex_delete_flow"
PATH = "/api/v1"


class Confirmation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str | None = Field(default=None, max_length=128)
    second_factor: Proof | None = None


def origin_check(request):
    if not any(provider.allowed_origin(request.headers.get("origin")) for provider in PROVIDERS.values()):
        raise HTTPException(403, "Invalid deletion request.")


def set_cookie(response, browser):
    response.set_cookie(COOKIE, browser, max_age=600, path=PATH, httponly=True,
                        secure=security.frontend_origin().startswith("https:"), samesite="lax")


def clear_cookie(response):
    response.delete_cookie(COOKIE, path=PATH, httponly=True,
                          secure=security.frontend_origin().startswith("https:"), samesite="lax")


def matches_browser(request, job):
    browser = request.cookies.get(COOKIE, "")
    return 16 <= len(browser) <= 128 and hmac.compare_digest(hash_token(browser), job.browser_hash)


def expired(job):
    return job.expires_at.replace(tzinfo=timezone.utc) <= deletion.now()


async def google_link(session, user_id):
    return (await session.execute(select(OAuthLink).where(OAuthLink.user_id == user_id,
                                                         OAuthLink.provider == "google"))).scalar_one_or_none()


@router.get("/api/v1/profile/deletion")
async def status(request: Request, user: User = Depends(get_current_user), session: AsyncSession = Depends(get_db)):
    job = (await session.execute(select(AccountDeletion).where(AccountDeletion.user_id == user.id))).scalar_one_or_none()
    link = await google_link(session, user.id)
    complete_revocation = bool(job and job.phase in REVOCATION_COMPLETE_PHASES)
    ready = bool(link and link.google_refresh_token)
    if ready:
        try:
            google_credentials.decrypt(link.google_refresh_token)
        except (InvalidToken, UnicodeDecodeError):
            ready = False
    result = {"password_setup_required": user.password_hash is None,
              "google_connection_required": bool(link and not ready and not complete_revocation),
              "can_finish": False, "csrf_token": None,
              "cleanup_pending": bool(job and job.phase in ACTIVE_DELETION_PHASES)}
    if job and job.auth_version == user.auth_version and not expired(job) and matches_browser(request, job) and job.phase in ACTIVE_DELETION_PHASES:
        result.update(can_finish=True, csrf_token=security.csrf_token("google", "delete:" + request.cookies[COOKIE]))
    return result


@router.post("/api/v1/profile/deletion/start")
async def start(payload: Confirmation, request: Request, response: Response,
                user: User = Depends(get_current_user), session: AsyncSession = Depends(get_db)):
    origin_check(request)
    user = (await session.execute(select(User).where(User.id == user.id).with_for_update()
                .execution_options(populate_existing=True))).scalar_one_or_none()
    if user is None:
        raise HTTPException(401, "Account no longer exists.")
    link = await google_link(session, user.id)
    job = (await session.execute(select(AccountDeletion).where(AccountDeletion.user_id == user.id).with_for_update())).scalar_one_or_none()
    resume = job is not None and job.phase in ACTIVE_DELETION_PHASES
    if user.password_hash is None:
        raise HTTPException(409, "Set your Nightflex password by signing in with your connected provider before deleting your account.")
    await two_factor.quota(session, "source:" + (request.client.host if request.client else "unknown"), settings.TWO_FACTOR_SOURCE_LIMIT)
    await two_factor.verify_sensitive(session, user, payload.password, payload.second_factor, purpose="deletion")
    if link and not (job and job.phase in REVOCATION_COMPLETE_PHASES):
        if not link.google_refresh_token:
            raise HTTPException(409, "Update your Google connection from your profile before deleting your account.")
        try:
            google_credentials.decrypt(link.google_refresh_token)
        except (InvalidToken, UnicodeDecodeError):
            raise HTTPException(409, "Update your Google connection from your profile before deleting your account.") from None
    browser = generate_opaque_token()
    if job is None:
        job = AccountDeletion(user_id=user.id)
        session.add(job)
    job.browser_hash = hash_token(browser)
    job.expires_at = deletion.now() + timedelta(minutes=10)
    job.auth_version = user.auth_version
    if not resume:
        job.phase = "ready"
    await two_factor.commit(session)
    set_cookie(response, browser)
    return {"csrf_token": security.csrf_token("google", "delete:" + browser)}


@router.post("/api/v1/profile/deletion/finish", status_code=204)
async def finish(request: Request, response: Response, user: User = Depends(get_current_user), session: AsyncSession = Depends(get_db)):
    origin_check(request)
    job = await deletion.locked_job(session, user.id)
    if job is None or job.auth_version != user.auth_version or expired(job) or not matches_browser(request, job) or job.phase not in ACTIVE_DELETION_PHASES:
        raise HTTPException(400, "Deletion verification expired or was not completed. Please start again.")
    supplied = request.headers.get("x-deletion-csrf", "")
    expected = security.csrf_token("google", "delete:" + request.cookies[COOKIE])
    if not supplied.isascii() or not hmac.compare_digest(supplied, expected):
        raise HTTPException(403, "Invalid deletion request.")
    await deletion.finalize(session, user, job)
    clear_cookie(response)


@router.post("/internal/deletion/validate")
async def validate_cleanup(request: Request, session: AsyncSession = Depends(get_db)):
    try:
        token = request.headers.get("authorization", "").removeprefix("Bearer ")
        claims = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM],
                            issuer=settings.JWT_ISSUER, audience="social-account-deletion", options={"require": ["exp", "sub", "jti"]})
        user_id, job_id = UUID(claims["sub"]), UUID(claims["jti"])
    except (jwt.PyJWTError, ValueError, KeyError):
        raise HTTPException(401, "Invalid cleanup authorization.") from None
    job = (await session.execute(select(AccountDeletion.id).where(AccountDeletion.id == job_id,
        AccountDeletion.user_id == user_id, AccountDeletion.phase == "deleting"))).first()
    if not job:
        raise HTTPException(403, "Cleanup not authorized.")
    return {"user_id": str(user_id)}
