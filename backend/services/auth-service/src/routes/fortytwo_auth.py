from src.app.deletion_state import has_active_deletion
import asyncio
import hmac
import logging
from datetime import datetime, timedelta, timezone
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.app import fortytwo_auth as intra, google_profile
from src.app.auth import issue_token_pair
from src.app.account_deletion import invalidated_fortytwo_attempt
from src.models.deleted_fortytwo_identity import DeletedFortyTwoIdentity
from src.core.database import get_db
from src.core.security import generate_opaque_token, hash_token, hash_password
from src.models.fortytwo_login_attempt import FortyTwoLoginAttempt
from src.models.oauth_link import OAuthLink
from src.models.user import User
from src.schemas.auth import TokenResponse
from src.core.password_policy import validate_new_password
from src.schemas.fortytwo_auth import FortyTwoSession, FortyTwoFinish

router = APIRouter(prefix="/api/v1/auth/42", tags=["auth"])
logger = logging.getLogger("uvicorn.error").getChild(__name__)
COOKIE = "nightflex_42_flow"
COOKIE_PATH = "/api/v1/auth/42"


def now() -> datetime:
    return datetime.now(timezone.utc)


def require_configuration() -> None:
    if not intra.configured():
        raise HTTPException(503, "42 Intra sign-in is not available yet. Please use your username and password.")


def set_cookie(response: Response, value: str) -> None:
    response.set_cookie(
        COOKIE, value, max_age=intra.FLOW_TTL_SECONDS, path=COOKIE_PATH,
        httponly=True, secure=intra.frontend_origin().startswith("https:"), samesite="lax",
    )


def clear_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE, path=COOKIE_PATH, httponly=True,
                           secure=intra.frontend_origin().startswith("https:"), samesite="lax")


def browser_token(request: Request) -> str:
    value = request.cookies.get(COOKIE, "")
    if not 16 <= len(value) <= 128:
        raise HTTPException(400, "42 Intra sign-in expired. Please start again.")
    return value


async def ready_attempt(request: Request, session: AsyncSession, *, lock: bool = False) -> FortyTwoLoginAttempt:
    require_configuration()
    query = select(FortyTwoLoginAttempt).where(
        FortyTwoLoginAttempt.browser_hash == hash_token(browser_token(request)),
        FortyTwoLoginAttempt.phase == "ready", FortyTwoLoginAttempt.expires_at > now(),
    )
    if lock:
        query = query.with_for_update()
    attempt = (await session.execute(query)).scalar_one_or_none()
    if attempt is None:
        raise HTTPException(400, "42 Intra sign-in expired or was already completed. Please start again.")
    return attempt


def require_csrf(request: Request) -> None:
    if not intra.allowed_request_origin(request.headers.get("origin")):
        logger.warning("fortytwo_sign_in rejected=origin received=%r expected=%r",
                       request.headers.get("origin", "")[:256], intra.frontend_origin())
        raise HTTPException(403, "Invalid sign-in request.")
    supplied = request.headers.get("x-42-csrf", "")
    if not supplied.isascii() or not hmac.compare_digest(supplied, intra.csrf_token(browser_token(request))):
        logger.warning("fortytwo_sign_in rejected=csrf header_present=%s", bool(supplied))
        raise HTTPException(403, "Invalid sign-in request.")


async def linked_user(session: AsyncSession, sub: str, *, lock: bool = False) -> User | None:
    query = select(User).join(OAuthLink, OAuthLink.user_id == User.id).where(
        OAuthLink.provider == "42", OAuthLink.provider_user_id == sub)
    if lock:
        query = query.with_for_update(of=User)
    return (await session.execute(query)).scalar_one_or_none()


async def email_exists(session: AsyncSession, email: str) -> bool:
    # Conservative collision handling: never merge identities by email.
    return (await session.execute(select(User.id).where(func.lower(User.email) == email.lower()).limit(1))).first() is not None


def failed_redirect(source: str, error: str) -> RedirectResponse:
    destination = f"/{source}?intra42_error={error}"
    response = RedirectResponse(intra.frontend_origin() + destination, status_code=303)
    clear_cookie(response)
    return response


async def create_attempt(request: Request, session: AsyncSession, *, source: str) -> tuple[str, str]:
    previous = request.cookies.get(COOKIE, "")
    await session.execute(delete(FortyTwoLoginAttempt).where(FortyTwoLoginAttempt.expires_at <= now()))
    if previous:
        await session.execute(delete(FortyTwoLoginAttempt).where(FortyTwoLoginAttempt.browser_hash == hash_token(previous)))
    browser, state = generate_opaque_token(), generate_opaque_token()
    session.add(FortyTwoLoginAttempt(browser_hash=hash_token(browser), state_hash=hash_token(state),
        phase="pending", source=source, started_at=now(), expires_at=now() + timedelta(seconds=intra.FLOW_TTL_SECONDS)))
    return browser, intra.authorization_url(state)


@router.get("/start")
async def start(request: Request, source: Literal["login", "register"] = "login", session: AsyncSession = Depends(get_db)):
    if not intra.configured():
        # Stay on this origin even if FRONTEND_URL itself is invalid.
        return RedirectResponse(f"/{source}?intra42_error=unavailable", status_code=303)
    await session.execute(delete(DeletedFortyTwoIdentity).where(DeletedFortyTwoIdentity.expires_at <= now()))
    browser, url = await create_attempt(request, session, source=source)
    await session.commit()
    response = RedirectResponse(url, status_code=303)
    set_cookie(response, browser)
    return response


@router.get("/callback")
async def callback(request: Request, session: AsyncSession = Depends(get_db)):
    require_configuration()
    state = request.query_params.get("state", "")
    browser = request.cookies.get(COOKIE, "")
    if not state or len(state) > 128 or not 16 <= len(browser) <= 128:
        return failed_redirect("login", "expired")
    # Claim the callback before contacting 42, preventing concurrent replay.
    attempt_id = (await session.execute(
        update(FortyTwoLoginAttempt).where(
            FortyTwoLoginAttempt.browser_hash == hash_token(browser),
            FortyTwoLoginAttempt.state_hash == hash_token(state),
            FortyTwoLoginAttempt.phase == "pending", FortyTwoLoginAttempt.expires_at > now(),
        ).values(phase="exchanging").returning(FortyTwoLoginAttempt.id)
    )).scalar_one_or_none()
    await session.commit()
    if attempt_id is None:
        return failed_redirect("login", "expired")
    attempt = await session.get(FortyTwoLoginAttempt, attempt_id)
    if attempt is None:
        return failed_redirect("login", "expired")
    source = attempt.source
    code = request.query_params.get("code", "")
    error = "cancelled" if request.query_params.get("error") == "access_denied" else "failed"
    try:
        if request.query_params.get("error") or not code or len(code) > 4096:
            raise ValueError("42 authorization did not complete")
        identity = await intra.exchange_identity(code)
        if await invalidated_fortytwo_attempt(session, identity["subject"], attempt.started_at):
            error = "expired"
            raise ValueError("Sign-in predates account deletion")
        user = await linked_user(session, identity["subject"])
        if user is not None and await has_active_deletion(session, user.id):
            error = "deletion_pending"
            raise ValueError("Deletion in progress")
        if user is None and await email_exists(session, identity["email"]):
            error = "account_exists"
            raise ValueError("Existing account must use its current login method")
        if user is not None and user.is_2fa_enabled:
            error = "verification_required"
            raise ValueError("Additional verification required")
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        logger.info("fortytwo_sign_in status=failed category=%s", type(exc).__name__)
        await session.execute(delete(FortyTwoLoginAttempt).where(FortyTwoLoginAttempt.id == attempt_id))
        await session.commit()
        return failed_redirect(source, error)
    # A new start in this browser can invalidate an in-flight callback.
    result = await session.execute(update(FortyTwoLoginAttempt).where(
        FortyTwoLoginAttempt.id == attempt_id, FortyTwoLoginAttempt.phase == "exchanging",
        FortyTwoLoginAttempt.expires_at > now(),
    ).execution_options(synchronize_session=False).values(**identity, phase="ready",
             expires_at=now() + timedelta(seconds=intra.FLOW_TTL_SECONDS)))
    await session.commit()
    if not result.rowcount:
        return failed_redirect(source, "expired")
    response = RedirectResponse(intra.frontend_origin() + "/auth/42/complete", status_code=303)
    set_cookie(response, browser)
    return response


@router.get("/session", response_model=FortyTwoSession)
async def current_session(request: Request, session: AsyncSession = Depends(get_db)):
    attempt = await ready_attempt(request, session)
    user = await linked_user(session, attempt.subject)
    return FortyTwoSession(csrf_token=intra.csrf_token(browser_token(request)),
                         requires_password=user is None or user.password_hash is None,
                         is_new_user=user is None)


@router.post("/finish", response_model=TokenResponse)
async def finish(request: Request, response: Response, payload: FortyTwoFinish | None = None,
                 session: AsyncSession = Depends(get_db)):
    require_configuration()
    require_csrf(request)
    attempt = await ready_attempt(request, session)
    user = await linked_user(session, attempt.subject, lock=True)
    attempt = await ready_attempt(request, session, lock=True)
    if await invalidated_fortytwo_attempt(session, attempt.subject, attempt.started_at):
        raise HTTPException(400, "Please start a new 42 Intra sign-in after account deletion.")
    if user is None and await email_exists(session, attempt.email):
        raise HTTPException(409, "An account already uses this email. Use your existing sign-in method.")
    if user is not None and user.is_2fa_enabled:
        raise HTTPException(403, "Additional verification is required. Use your existing sign-in method.")
    if user is not None and await has_active_deletion(session, user.id):
        raise HTTPException(409, "Account deletion is in progress. Return to your profile to finish cleanup.")
    password_hash = None
    if user is None or user.password_hash is None:
        if payload is None or not payload.password:
            raise HTTPException(400, "Choose a Nightflex password to continue.")
        if payload.password != payload.password_confirm:
            raise HTTPException(400, "Passwords do not match.")
        try:
            validate_new_password(payload.password)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        password_hash = await asyncio.to_thread(hash_password, payload.password)
    elif payload is not None and (payload.password is not None or payload.password_confirm is not None):
        raise HTTPException(409, "A password is already set. Restart 42 Intra sign-in to continue.")
    try:
        if user is None:
            if await email_exists(session, attempt.email):
                raise HTTPException(409, "An account already uses this email. Use your existing sign-in method.")
            avatar = await google_profile.import_avatar(attempt.picture_url, validate_url=intra.allowed_picture_url)
            user = await google_profile.create_user(
                session, email=attempt.email, first_name=attempt.first_name or "",
                last_name=attempt.last_name or "", avatar=avatar, password_hash=password_hash, username_seed=attempt.login, is_verified=False,
            )
            session.add(OAuthLink(user_id=user.id, provider="42", provider_user_id=attempt.subject))
        elif password_hash is not None:
            user.password_hash = password_hash
        await session.delete(attempt)
        # Account, 42 link, handoff consumption and refresh token commit together.
        tokens = await issue_token_pair(session, user)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(409, "The account was registered in another sign-in attempt. Please restart sign-in.")
    except ValueError:
        await session.rollback()
        raise HTTPException(409, "Could not create your account. Please restart sign-in.")
    clear_cookie(response)
    return tokens
