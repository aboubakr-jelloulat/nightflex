import hmac
import logging
from datetime import datetime, timedelta, timezone
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from google.auth.exceptions import GoogleAuthError
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.app import google_auth as google
from src.app.auth import issue_token_pair
from src.core.database import get_db
from src.core.security import generate_opaque_token, hash_token
from src.models.google_login_attempt import GoogleLoginAttempt
from src.models.oauth_link import OAuthLink
from src.models.user import User
from src.schemas.auth import TokenResponse
from src.schemas.google_auth import GoogleRegistration, GoogleSession

router = APIRouter(prefix="/api/v1/auth/google", tags=["auth"])
logger = logging.getLogger("uvicorn.error").getChild(__name__)
COOKIE = "nightflex_google_flow"
COOKIE_PATH = "/api/v1/auth/google"


def now() -> datetime:
    return datetime.now(timezone.utc)


def require_configuration() -> None:
    if not google.configured():
        raise HTTPException(503, "Google sign-in is not available yet. Please use your username and password.")


def set_cookie(response: Response, value: str) -> None:
    response.set_cookie(
        COOKIE, value, max_age=google.FLOW_TTL_SECONDS, path=COOKIE_PATH,
        httponly=True, secure=google.frontend_origin().startswith("https:"), samesite="lax",
    )


def clear_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE, path=COOKIE_PATH, httponly=True,
                           secure=google.frontend_origin().startswith("https:"), samesite="lax")


def browser_token(request: Request) -> str:
    value = request.cookies.get(COOKIE, "")
    if not 16 <= len(value) <= 128:
        raise HTTPException(400, "Google sign-in expired. Please start again.")
    return value


async def ready_attempt(request: Request, session: AsyncSession, *, lock: bool = False) -> GoogleLoginAttempt:
    require_configuration()
    query = select(GoogleLoginAttempt).where(
        GoogleLoginAttempt.browser_hash == hash_token(browser_token(request)),
        GoogleLoginAttempt.phase == "ready", GoogleLoginAttempt.expires_at > now(),
    )
    if lock:
        query = query.with_for_update()
    attempt = (await session.execute(query)).scalar_one_or_none()
    if attempt is None:
        raise HTTPException(400, "Google sign-in expired or was already completed. Please start again.")
    return attempt


def require_csrf(request: Request) -> None:
    if request.headers.get("origin") != google.frontend_origin():
        raise HTTPException(403, "Invalid sign-in request.")
    supplied = request.headers.get("x-google-csrf", "")
    if not supplied.isascii() or not hmac.compare_digest(supplied, google.csrf_token(browser_token(request))):
        raise HTTPException(403, "Invalid sign-in request.")


async def linked_user(session: AsyncSession, sub: str) -> User | None:
    return (await session.execute(
        select(User).join(OAuthLink, OAuthLink.user_id == User.id)
        .where(OAuthLink.provider == "google", OAuthLink.provider_user_id == sub)
    )).scalar_one_or_none()


async def email_exists(session: AsyncSession, email: str) -> bool:
    # Conservative collision handling: never merge identities by email.
    return (await session.execute(select(User.id).where(func.lower(User.email) == email.lower()).limit(1))).first() is not None


def failed_redirect(source: str, error: str) -> RedirectResponse:
    response = RedirectResponse(f"{google.frontend_origin()}/{source}?google_error={error}", status_code=303)
    clear_cookie(response)
    return response


@router.get("/config")
async def configuration() -> dict:
    return {"enabled": google.configured()}


@router.get("/start")
async def start(request: Request, source: Literal["login", "register"] = "login", session: AsyncSession = Depends(get_db)):
    require_configuration()
    previous = request.cookies.get(COOKIE, "")
    await session.execute(delete(GoogleLoginAttempt).where(GoogleLoginAttempt.expires_at <= now()))
    if previous:
        await session.execute(delete(GoogleLoginAttempt).where(GoogleLoginAttempt.browser_hash == hash_token(previous)))
    browser, state, nonce, verifier = (generate_opaque_token() for _ in range(4))
    session.add(GoogleLoginAttempt(
        browser_hash=hash_token(browser), state_hash=hash_token(state), nonce_hash=hash_token(nonce),
        code_verifier=verifier, phase="pending", source=source,
        expires_at=now() + timedelta(seconds=google.FLOW_TTL_SECONDS),
    ))
    await session.commit()
    response = RedirectResponse(google.authorization_url(state, nonce, verifier), status_code=303)
    set_cookie(response, browser)
    return response


@router.get("/callback")
async def callback(request: Request, session: AsyncSession = Depends(get_db)):
    require_configuration()
    state = request.query_params.get("state", "")
    browser = request.cookies.get(COOKIE, "")
    if not state or len(state) > 128 or not 16 <= len(browser) <= 128:
        return failed_redirect("login", "expired")
    # Claim the callback before contacting Google, preventing concurrent replay.
    attempt_id = (await session.execute(
        update(GoogleLoginAttempt).where(
            GoogleLoginAttempt.browser_hash == hash_token(browser),
            GoogleLoginAttempt.state_hash == hash_token(state),
            GoogleLoginAttempt.phase == "pending", GoogleLoginAttempt.expires_at > now(),
        ).values(phase="exchanging").returning(GoogleLoginAttempt.id)
    )).scalar_one_or_none()
    await session.commit()
    if attempt_id is None:
        return failed_redirect("login", "expired")
    attempt = await session.get(GoogleLoginAttempt, attempt_id)
    source = attempt.source
    code = request.query_params.get("code", "")
    error = "cancelled" if request.query_params.get("error") == "access_denied" else "failed"
    try:
        if request.query_params.get("error") or not code or len(code) > 4096:
            raise ValueError("Google authorization did not complete")
        identity = await google.exchange_identity(code, attempt.code_verifier, attempt.nonce_hash)
        user = await linked_user(session, identity["google_sub"])
        if user is None and await email_exists(session, identity["email"]):
            error = "account_exists"
            raise ValueError("Existing account must use its current login method")
        if user is not None and user.is_2fa_enabled:
            error = "verification_required"
            raise ValueError("Additional verification required")
    except (httpx.HTTPError, GoogleAuthError, ValueError, KeyError, TypeError) as exc:
        logger.info("google_sign_in status=failed category=%s", type(exc).__name__)
        await session.execute(delete(GoogleLoginAttempt).where(GoogleLoginAttempt.id == attempt_id))
        await session.commit()
        return failed_redirect(source, error)
    # A new start in this browser can invalidate an in-flight callback.
    result = await session.execute(update(GoogleLoginAttempt).where(
        GoogleLoginAttempt.id == attempt_id, GoogleLoginAttempt.phase == "exchanging",
        GoogleLoginAttempt.expires_at > now(),
    ).execution_options(synchronize_session=False).values(**identity, phase="ready", nonce_hash=None, code_verifier=None,
             expires_at=now() + timedelta(seconds=google.FLOW_TTL_SECONDS)))
    await session.commit()
    if not result.rowcount:
        return failed_redirect(source, "expired")
    response = RedirectResponse(google.frontend_origin() + "/auth/google/complete", status_code=303)
    set_cookie(response, browser)
    return response


@router.get("/session", response_model=GoogleSession)
async def current_session(request: Request, session: AsyncSession = Depends(get_db)):
    attempt = await ready_attempt(request, session)
    user = await linked_user(session, attempt.google_sub)
    return GoogleSession(
        status="login" if user else "registration", csrf_token=google.csrf_token(browser_token(request)),
        first_name=attempt.first_name or "", last_name=attempt.last_name or "",
    )


@router.post("/finish", response_model=TokenResponse)
async def finish(request: Request, response: Response, session: AsyncSession = Depends(get_db)):
    require_configuration()
    require_csrf(request)
    attempt = await ready_attempt(request, session, lock=True)
    user = await linked_user(session, attempt.google_sub)
    if user is None:
        raise HTTPException(409, "Complete your profile before signing in.")
    if user.is_2fa_enabled:
        raise HTTPException(403, "Additional verification is required. Use your existing sign-in method.")
    await session.delete(attempt)
    # The deletion and token creation commit together; only one caller can finish.
    tokens = await issue_token_pair(session, user)
    clear_cookie(response)
    return tokens


@router.post("/register", response_model=TokenResponse, status_code=201)
async def register(payload: GoogleRegistration, request: Request, response: Response, session: AsyncSession = Depends(get_db)):
    require_configuration()
    require_csrf(request)
    attempt = await ready_attempt(request, session, lock=True)
    if await linked_user(session, attempt.google_sub) is not None or await email_exists(session, attempt.email):
        raise HTTPException(409, "An account already exists. Please restart sign-in using your existing login method.")
    if (await session.execute(select(User.id).where(User.username == payload.username))).first():
        raise HTTPException(409, "That username is already taken. Choose another.")
    user = User(**payload.model_dump(), email=attempt.email, password_hash=None, is_verified=True)
    try:
        session.add(user)
        await session.flush()
        session.add(OAuthLink(user_id=user.id, provider="google", provider_user_id=attempt.google_sub))
        await session.delete(attempt)
        tokens = await issue_token_pair(session, user)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(409, "The username or account is already in use. Choose another username or restart sign-in.")
    clear_cookie(response)
    return tokens
