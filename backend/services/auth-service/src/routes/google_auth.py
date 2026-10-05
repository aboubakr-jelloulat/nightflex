from src.app.deletion_state import ACTIVE_DELETION_PHASES, has_active_deletion
import asyncio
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

from src.app import google_auth as google, google_profile, google_credentials
from src.app.auth import issue_token_pair
from src.app.account_deletion import invalidated_google_attempt
from src.models.deleted_google_identity import DeletedGoogleIdentity
from src.core.database import get_db
from src.core.security import generate_opaque_token, hash_token, hash_password
from src.models.google_login_attempt import GoogleLoginAttempt
from src.models.oauth_link import OAuthLink
from src.models.user import User
from src.models.account_deletion import AccountDeletion
from src.routes.profile import get_current_user
from src.schemas.auth import TokenResponse
from src.core.password_policy import validate_new_password
from src.schemas.google_auth import GoogleSession, GoogleFinish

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
        GoogleLoginAttempt.phase == "ready", GoogleLoginAttempt.target_user_id.is_(None), GoogleLoginAttempt.expires_at > now(),
    )
    if lock:
        query = query.with_for_update()
    attempt = (await session.execute(query)).scalar_one_or_none()
    if attempt is None:
        raise HTTPException(400, "Google sign-in expired or was already completed. Please start again.")
    return attempt


def require_csrf(request: Request) -> None:
    if not google.allowed_request_origin(request.headers.get("origin")):
        logger.warning("google_sign_in rejected=origin received=%r expected=%r",
                       request.headers.get("origin", "")[:256], google.frontend_origin())
        raise HTTPException(403, "Invalid sign-in request.")
    supplied = request.headers.get("x-google-csrf", "")
    if not supplied.isascii() or not hmac.compare_digest(supplied, google.csrf_token(browser_token(request))):
        logger.warning("google_sign_in rejected=csrf header_present=%s", bool(supplied))
        raise HTTPException(403, "Invalid sign-in request.")


async def linked_user(session: AsyncSession, sub: str, *, lock: bool = False) -> User | None:
    query = select(User).join(OAuthLink, OAuthLink.user_id == User.id).where(
        OAuthLink.provider == "google", OAuthLink.provider_user_id == sub)
    if lock:
        query = query.with_for_update(of=User)
    return (await session.execute(query)).scalar_one_or_none()


async def email_exists(session: AsyncSession, email: str) -> bool:
    # Conservative collision handling: never merge identities by email.
    return (await session.execute(select(User.id).where(func.lower(User.email) == email.lower()).limit(1))).first() is not None


def failed_redirect(source: str, error: str) -> RedirectResponse:
    destination = f"/profile?google_connection_error={error}" if source == "connection" else f"/{source}?google_error={error}"
    response = RedirectResponse(google.frontend_origin() + destination, status_code=303)
    clear_cookie(response)
    return response


async def create_attempt(request: Request, session: AsyncSession, *, source: str,
                         target_user_id=None, consent: bool = False) -> tuple[str, str]:
    previous = request.cookies.get(COOKIE, "")
    await session.execute(delete(GoogleLoginAttempt).where(GoogleLoginAttempt.expires_at <= now()))
    if previous:
        await session.execute(delete(GoogleLoginAttempt).where(GoogleLoginAttempt.browser_hash == hash_token(previous)))
    browser, state, nonce, verifier = (generate_opaque_token() for _ in range(4))
    session.add(GoogleLoginAttempt(
        browser_hash=hash_token(browser), state_hash=hash_token(state), nonce_hash=hash_token(nonce),
        code_verifier=verifier, phase="pending", source=source, target_user_id=target_user_id, consent_requested=consent,
        started_at=now(), expires_at=now() + timedelta(seconds=google.FLOW_TTL_SECONDS),
    ))
    return browser, google.authorization_url(state, nonce, verifier, consent=consent)


@router.get("/start")
async def start(request: Request, source: Literal["login", "register"] = "login", session: AsyncSession = Depends(get_db)):
    if not google.configured():
        # Stay on this origin even if FRONTEND_URL itself is invalid.
        return RedirectResponse(f"/{source}?google_error=unavailable", status_code=303)
    google_credentials.cipher()
    await session.execute(delete(DeletedGoogleIdentity).where(DeletedGoogleIdentity.expires_at <= now()))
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
    if attempt is None:
        return failed_redirect("login", "expired")
    source = attempt.source
    code = request.query_params.get("code", "")
    error = "cancelled" if request.query_params.get("error") == "access_denied" else "failed"
    try:
        if request.query_params.get("error") or not code or len(code) > 4096:
            raise ValueError("Google authorization did not complete")
        identity = await google.exchange_identity(code, attempt.code_verifier, attempt.nonce_hash)
        if await invalidated_google_attempt(session, identity["google_sub"], attempt.started_at):
            error = "expired"
            raise ValueError("Sign-in predates account deletion")
        user = await linked_user(session, identity["google_sub"])
        if attempt.target_user_id is not None and (user is None or user.id != attempt.target_user_id):
            error = "account_mismatch"
            raise ValueError("Wrong linked Google account")
        if user is not None and await has_active_deletion(session, user.id):
            error = "deletion_pending"
            raise ValueError("Deletion in progress")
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
    refresh_token = identity.pop("refresh_token", None)
    link = (await session.execute(select(OAuthLink).where(OAuthLink.provider == "google",
                  OAuthLink.provider_user_id == identity["google_sub"]))).scalar_one_or_none()
    if not refresh_token and (source == "connection" or link is None or not link.google_refresh_token):
        if attempt.consent_requested:
            await session.delete(attempt)
            await session.commit()
            return failed_redirect(source, "credential_missing")
        # Existing Google consent may omit a refresh token. Ask once, during sign-in.
        state, nonce, verifier = (generate_opaque_token() for _ in range(3))
        result = await session.execute(update(GoogleLoginAttempt).where(
            GoogleLoginAttempt.id == attempt_id, GoogleLoginAttempt.phase == "exchanging",
            GoogleLoginAttempt.expires_at > now()).execution_options(synchronize_session=False).values(phase="pending", consent_requested=True,
            state_hash=hash_token(state), nonce_hash=hash_token(nonce), code_verifier=verifier))
        await session.commit()
        if not result.rowcount:
            return failed_redirect(source, "expired")
        return RedirectResponse(google.authorization_url(state, nonce, verifier, consent=True), status_code=303)
    encrypted = google_credentials.encrypt(refresh_token) if refresh_token else None
    if source == "connection":
        # Lock the owner before saving; deletion starts take the same lock.
        owner = (await session.execute(select(User).where(User.id == attempt.target_user_id)
                 .with_for_update())).scalar_one_or_none()
        claimed = (await session.execute(select(GoogleLoginAttempt).where(
            GoogleLoginAttempt.id == attempt_id, GoogleLoginAttempt.phase == "exchanging",
            GoogleLoginAttempt.expires_at > now()).with_for_update())).scalar_one_or_none()
        job = (await session.execute(select(AccountDeletion).where(AccountDeletion.user_id == attempt.target_user_id))).scalar_one_or_none()
        if owner is None or claimed is None or (job and job.phase in ACTIVE_DELETION_PHASES):
            await session.rollback()
            return failed_redirect(source, "expired")
        link.google_refresh_token = encrypted
        await session.delete(claimed)
        await session.commit()
        response = RedirectResponse(google.frontend_origin() + "/profile?google_connection=updated", status_code=303)
        clear_cookie(response)
        return response
    # A new start in this browser can invalidate an in-flight callback.
    result = await session.execute(update(GoogleLoginAttempt).where(
        GoogleLoginAttempt.id == attempt_id, GoogleLoginAttempt.phase == "exchanging",
        GoogleLoginAttempt.expires_at > now(),
    ).execution_options(synchronize_session=False).values(**identity, google_refresh_token=encrypted, phase="ready", nonce_hash=None, code_verifier=None,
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
    return GoogleSession(csrf_token=google.csrf_token(browser_token(request)),
                         requires_password=user is None or user.password_hash is None,
                         is_new_user=user is None)


@router.post("/finish", response_model=TokenResponse)
async def finish(request: Request, response: Response, payload: GoogleFinish | None = None,
                 session: AsyncSession = Depends(get_db)):
    require_configuration()
    require_csrf(request)
    attempt = await ready_attempt(request, session)
    user = await linked_user(session, attempt.google_sub, lock=True)
    attempt = await ready_attempt(request, session, lock=True)
    if await invalidated_google_attempt(session, attempt.google_sub, attempt.started_at):
        raise HTTPException(400, "Please start a new Google sign-in after account deletion.")
    if user is None and await email_exists(session, attempt.email):
        raise HTTPException(409, "An account already uses this email. Use your existing sign-in method.")
    if user is not None and user.is_2fa_enabled:
        raise HTTPException(403, "Additional verification is required. Use your existing sign-in method.")
    if user is not None and await has_active_deletion(session, user.id):
        raise HTTPException(409, "Account deletion is in progress. Return to your profile to finish cleanup.")
    link = (await session.execute(select(OAuthLink).where(OAuthLink.provider == "google",
            OAuthLink.provider_user_id == attempt.google_sub))).scalar_one_or_none()
    if not attempt.google_refresh_token and (link is None or not link.google_refresh_token):
        raise HTTPException(409, "Google connection setup is incomplete. Please restart Google sign-in.")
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
        raise HTTPException(409, "A password is already set. Restart Google sign-in to continue.")
    try:
        if user is None:
            if await email_exists(session, attempt.email):
                raise HTTPException(409, "An account already uses this email. Use your existing sign-in method.")
            avatar = await google_profile.import_avatar(attempt.picture_url)
            user = await google_profile.create_user(
                session, email=attempt.email, first_name=attempt.first_name or "",
                last_name=attempt.last_name or "", avatar=avatar, password_hash=password_hash,
            )
            session.add(OAuthLink(user_id=user.id, provider="google", provider_user_id=attempt.google_sub,
                                  google_refresh_token=attempt.google_refresh_token))
        elif password_hash is not None:
            user.password_hash = password_hash
        if link is not None and attempt.google_refresh_token:
            link.google_refresh_token = attempt.google_refresh_token
        await session.delete(attempt)
        # Account, Google link, handoff consumption and refresh token commit together.
        tokens = await issue_token_pair(session, user)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(409, "The account was registered in another sign-in attempt. Please restart sign-in.")
    except ValueError:
        await session.rollback()
        raise HTTPException(409, "Could not create your account. Please restart sign-in.")
    clear_cookie(response)
    return tokens


@router.post("/connection/start")
async def start_connection(request: Request, response: Response,
                           user: User = Depends(get_current_user), session: AsyncSession = Depends(get_db)):
    require_configuration()
    google_credentials.cipher()
    if not google.allowed_request_origin(request.headers.get("origin")):
        raise HTTPException(403, "Invalid connection request.")
    await session.execute(select(User.id).where(User.id == user.id).with_for_update())
    link = (await session.execute(select(OAuthLink).where(OAuthLink.user_id == user.id,
                                OAuthLink.provider == "google"))).scalar_one_or_none()
    if link is None:
        raise HTTPException(400, "This account is not linked to Google.")
    if await has_active_deletion(session, user.id):
        raise HTTPException(409, "Account deletion is in progress. Retry cleanup first.")
    browser, url = await create_attempt(request, session, source="connection",
                                        target_user_id=user.id, consent=True)
    await session.commit()
    set_cookie(response, browser)
    return {"authorization_url": url}
