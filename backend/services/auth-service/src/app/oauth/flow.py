from src.app.deletion_state import has_active_deletion
import asyncio
import hmac
import logging
from datetime import datetime, timedelta, timezone
from typing import Literal

import httpx
from src.schemas.legal import require_policy_acceptance, TERMS_VERSION, PRIVACY_VERSION
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from sqlalchemy import delete, func, select, update, tuple_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.core import browser_security as security
from src.app.oauth import profile, linking
from src.app.oauth.providers.base import Provider
from src.app import two_factor, signup_codes, email_codes
from src.core.two_factor import utc
from src.schemas.two_factor import ChallengeResponse, SensitiveRequest
from src.core.rate_limit import source_limit, quota
from src.core.config import settings

from src.app.account_deletion import invalidated_oauth_attempt
from src.models.deleted_oauth_identity import DeletedOAuthIdentity
from src.core.database import get_db
from src.core.security import generate_opaque_token, hash_token, hash_password
from src.models.oauth_login_attempt import OAuthLoginAttempt
from src.models.oauth_link import OAuthLink
from src.models.user import User
from src.routes.profile import get_current_user
from src.schemas.auth import TokenResponse
from src.app.auth import IssuedSession
from src.core.session_cookie import session_response
from src.core.password_policy import validate_new_password
from src.schemas.oauth import OAuthSession, OAuthFinish, OAuthEmailChallenge
from src.schemas.registration import RegistrationCode

FLOW_TTL_SECONDS = 600

logger = logging.getLogger("uvicorn.error").getChild(__name__)



def build_router(provider: Provider) -> APIRouter:
    router = APIRouter(prefix=provider.path, tags=["auth"])

    def now() -> datetime:
        return datetime.now(timezone.utc)


    def require_configuration() -> None:
        if not provider.configured():
            raise HTTPException(503, f"{provider.label} sign-in is not available yet. Please use your username and password.")


    def set_cookie(response: Response, value: str) -> None:
        response.set_cookie(
            provider.cookie, value, max_age=2 * FLOW_TTL_SECONDS, path=provider.path,
            httponly=True, secure=security.frontend_origin().startswith("https:"), samesite="lax",
        )


    # Only /start writes the binding cookie. Late responses cannot erase/overwrite a
    # newer flow; consumed rows make the remaining opaque cookie inert until expiry.

    def browser_token(request: Request) -> str:
        value = request.cookies.get(provider.cookie, "")
        if not 16 <= len(value) <= 128:
            raise HTTPException(410, f"{provider.label} sign-in expired. Please start again.")
        return value


    async def ready_attempt(request: Request, session: AsyncSession, *, lock: bool = False) -> OAuthLoginAttempt:
        require_configuration()
        query = select(OAuthLoginAttempt).where(
            OAuthLoginAttempt.provider == provider.key,
            OAuthLoginAttempt.browser_hash == hash_token(browser_token(request)),
            OAuthLoginAttempt.phase.in_(["ready", "linking", "email_pending"]), OAuthLoginAttempt.source != "connection",
            OAuthLoginAttempt.expires_at > now(),
        )
        if lock:
            query = query.with_for_update().execution_options(populate_existing=True)
        attempt = (await session.execute(query)).scalar_one_or_none()
        if attempt is None:
            raise HTTPException(410, f"{provider.label} sign-in expired or was already completed. Please start again.")
        return attempt


    def require_csrf(request: Request) -> None:
        if not provider.allowed_origin(request.headers.get("origin")):
            logger.warning("oauth_sign_in provider=%s rejected=origin received=%r expected=%r",
                           provider.key, request.headers.get("origin", "")[:256], security.frontend_origin())
            raise HTTPException(403, "Invalid sign-in request.")
        supplied = request.headers.get(f"x-{provider.key}-csrf", "")
        if not supplied.isascii() or not hmac.compare_digest(supplied, security.csrf_token(provider.key, browser_token(request))):
            logger.warning("oauth_sign_in provider=%s rejected=csrf header_present=%s", provider.key, bool(supplied))
            raise HTTPException(403, "Invalid sign-in request.")


    async def linked_user(session: AsyncSession, sub: str, *, lock: bool = False) -> User | None:
        query = select(User).join(OAuthLink, OAuthLink.user_id == User.id).where(
            OAuthLink.provider == provider.key, OAuthLink.provider_user_id == sub)
        if lock:
            query = query.with_for_update(of=User).execution_options(populate_existing=True)
        return (await session.execute(query)).scalar_one_or_none()


    async def email_exists(session: AsyncSession, email: str) -> bool:
        return (await session.execute(select(User.id).where(func.lower(User.email) == email.lower()).limit(1))).first() is not None


    async def completion_user(session, attempt, *, lock=False):
        if attempt.phase != "linking":
            return await linked_user(session, attempt.subject, lock=lock)
        query = select(User).where(User.id == attempt.target_user_id)
        if lock:
            query = query.with_for_update().execution_options(populate_existing=True)
        user = (await session.execute(query)).scalar_one_or_none()
        if (user is None or not attempt.email or user.email.lower() != attempt.email.lower()
                or user.auth_version != attempt.auth_version):
            raise HTTPException(409, "Account security changed. Please restart sign-in.")
        await two_factor.available(session, user)
        await linking.check_connection(session, user, provider.key, attempt.subject)
        if user.password_hash is None:
            raise HTTPException(409, "Use your existing sign-in method or password recovery before connecting this provider.")
        return user


    def failed_redirect(source: str, error: str) -> RedirectResponse:
        destination = f"/profile?google_connection_error={error}" if source == "connection" else f"/{source}?{provider.error_key}={error}"
        response = RedirectResponse(security.frontend_origin() + destination, status_code=303)
        return response


    async def create_attempt(request: Request, session: AsyncSession, *, source: str,
                             target_user_id=None, consent: bool = False, auth_version=None) -> tuple[str, str]:
        previous = request.cookies.get(provider.cookie, "")
        expired = select(OAuthLoginAttempt.id).where(OAuthLoginAttempt.expires_at <= now()).limit(100)
        await session.execute(delete(OAuthLoginAttempt).where(OAuthLoginAttempt.id.in_(expired)))
        if previous:
            await session.execute(delete(OAuthLoginAttempt).where(OAuthLoginAttempt.provider == provider.key, OAuthLoginAttempt.browser_hash == hash_token(previous)))
        browser, state = generate_opaque_token(), generate_opaque_token()
        nonce = generate_opaque_token() if provider.oidc else None
        verifier = generate_opaque_token() if provider.oidc else None
        session.add(OAuthLoginAttempt(
            provider=provider.key,
            browser_hash=hash_token(browser), state_hash=hash_token(state), nonce_hash=hash_token(nonce) if nonce else None,
            code_verifier=verifier, phase="pending", source=source, target_user_id=target_user_id, consent_requested=consent,
            started_at=now(), expires_at=now() + timedelta(seconds=FLOW_TTL_SECONDS), auth_version=auth_version,
        ))
        return browser, provider.authorization_url(state, nonce, verifier, consent=consent)


    async def navigation_limit(request, session, source="login"):
        try:
            await source_limit(request, session)
        except HTTPException as exc:
            if exc.status_code != 429:
                raise
            response = failed_redirect(source, "rate_limited")
            response.headers.update(exc.headers or {})
            return response
        return None


    @router.get("/start")
    async def start(request: Request, source: Literal["login", "register"] = "login", session: AsyncSession = Depends(get_db)):
        limited = await navigation_limit(request, session, source)
        if limited is not None:
            return limited
        if not provider.configured():
            # Stay on this origin even if FRONTEND_URL itself is invalid.
            return RedirectResponse(f"/{source}?{provider.error_key}=unavailable", status_code=303)
        provider.prepare()
        expired = select(DeletedOAuthIdentity.provider, DeletedOAuthIdentity.subject_hash).where(
            DeletedOAuthIdentity.expires_at <= now()).limit(100)
        await session.execute(delete(DeletedOAuthIdentity).where(
            tuple_(DeletedOAuthIdentity.provider, DeletedOAuthIdentity.subject_hash).in_(expired)))
        browser, url = await create_attempt(request, session, source=source)
        await session.commit()
        response = RedirectResponse(url, status_code=303)
        set_cookie(response, browser)
        return response


    @router.get("/callback")
    async def callback(request: Request, session: AsyncSession = Depends(get_db)):
        limited = await navigation_limit(request, session)
        if limited is not None:
            return limited
        require_configuration()
        state = request.query_params.get("state", "")
        browser = request.cookies.get(provider.cookie, "")
        if not state or len(state) > 128 or not 16 <= len(browser) <= 128:
            return failed_redirect("login", "expired")
        # Claim the callback before contacting the provider, preventing concurrent replay.
        attempt_id = (await session.execute(
            update(OAuthLoginAttempt).where(
                OAuthLoginAttempt.provider == provider.key,
                OAuthLoginAttempt.browser_hash == hash_token(browser),
                OAuthLoginAttempt.state_hash == hash_token(state),
                OAuthLoginAttempt.phase == "pending", OAuthLoginAttempt.expires_at > now(),
            ).values(phase="exchanging").returning(OAuthLoginAttempt.id)
        )).scalar_one_or_none()
        await session.commit()
        if attempt_id is None:
            return failed_redirect("login", "expired")
        attempt = await session.get(OAuthLoginAttempt, attempt_id)
        if attempt is None:
            return failed_redirect("login", "expired")
        source = attempt.source
        code = request.query_params.get("code", "")
        error = "cancelled" if request.query_params.get("error") == "access_denied" else "failed"
        try:
            if request.query_params.get("error") or not code or len(code) > 4096:
                raise ValueError("Provider authorization did not complete")
            exchange = await provider.exchange(code, attempt)
            identity = exchange.identity
            # A login hint is advisory; bind the retry to the verified identity.
            if attempt.subject is not None and identity["subject"] != attempt.subject:
                error = "account_mismatch"
                raise ValueError("Consent retry returned a different account")
            if await invalidated_oauth_attempt(session, provider.key, identity["subject"], attempt.started_at):
                error = "expired"
                raise ValueError("Sign-in predates account deletion")
            user = await linked_user(session, identity["subject"])
            if attempt.target_user_id is not None and (user is None or user.id != attempt.target_user_id):
                error = "account_mismatch"
                raise ValueError("Wrong linked provider account")
            if user is None and not identity["email"]:
                error = "email_required"
                raise ValueError("An email is required to create an account")
            linking_user = None
            if user is None:
                linking_user = (await session.execute(select(User).where(
                    func.lower(User.email) == identity["email"].lower()))).scalar_one_or_none()
                if linking_user is not None:
                    existing = await session.scalar(select(OAuthLink.id).where(
                        OAuthLink.user_id == linking_user.id, OAuthLink.provider == provider.key))
                    if existing is not None:
                        error = "connection_conflict"
                        raise ValueError("Account already has a different provider connection")
                    if linking_user.password_hash is None:
                        error = "password_required"
                        raise ValueError("Existing account needs password recovery")
                    user = linking_user
            if user is not None and await has_active_deletion(session, user.id):
                error = "deletion_pending"
                raise ValueError("Deletion in progress")
            if user is not None and user.auth_changed_at is not None and utc(attempt.started_at) <= utc(user.auth_changed_at):
                error = "expired"
                raise ValueError("Authentication predates a security change")
        except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as exc:
            logger.info("oauth_sign_in provider=%s status=failed category=%s", provider.key, type(exc).__name__)
            await session.execute(delete(OAuthLoginAttempt).where(OAuthLoginAttempt.id == attempt_id))
            await session.commit()
            return failed_redirect(source, error)
        credential = exchange.credential
        link = None
        if provider.retains_credential:
            link = (await session.execute(select(OAuthLink).where(OAuthLink.provider == provider.key,
                          OAuthLink.provider_user_id == identity["subject"]))).scalar_one_or_none()
        if provider.retains_credential and not credential and (source == "connection" or not provider.stored_credential(link)):
            if attempt.consent_requested:
                await session.delete(attempt)
                await session.commit()
                return failed_redirect(source, "credential_missing")
            # Existing Google consent may omit a refresh token. Ask once, during sign-in.
            state, nonce, verifier = (generate_opaque_token() for _ in range(3))
            result = await session.execute(update(OAuthLoginAttempt).where(
                OAuthLoginAttempt.id == attempt_id, OAuthLoginAttempt.phase == "exchanging",
                OAuthLoginAttempt.expires_at > now()).execution_options(synchronize_session=False).values(phase="pending", consent_requested=True,
                state_hash=hash_token(state), nonce_hash=hash_token(nonce), code_verifier=verifier,
                subject=identity["subject"]))
            await session.commit()
            if not result.rowcount:
                return failed_redirect(source, "expired")
            return RedirectResponse(provider.consent_retry_url(state, nonce, verifier, identity["subject"]), status_code=303)
        encrypted = provider.encrypt_credential(credential)
        if source == "connection":
            # Lock the owner before saving; deletion starts take the same lock.
            owner = (await session.execute(select(User).where(User.id == attempt.target_user_id)
                     .with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()
            claimed = (await session.execute(select(OAuthLoginAttempt).where(
                OAuthLoginAttempt.id == attempt_id, OAuthLoginAttempt.phase == "exchanging",
                OAuthLoginAttempt.expires_at > now()).with_for_update())).scalar_one_or_none()
            if owner is None or claimed is None or claimed.auth_version != owner.auth_version or await has_active_deletion(session, owner.id):
                await session.rollback()
                return failed_redirect(source, "expired")
            provider.store_credential(link, encrypted)
            await session.delete(claimed)
            await session.commit()
            response = RedirectResponse(security.frontend_origin() + "/profile?google_connection=updated", status_code=303)
            return response
        # A new start in this browser can invalidate an in-flight callback.
        result = await session.execute(update(OAuthLoginAttempt).where(
            OAuthLoginAttempt.id == attempt_id, OAuthLoginAttempt.phase == "exchanging",
            OAuthLoginAttempt.expires_at > now(),
        ).execution_options(synchronize_session=False).values(**identity, provider_credential=encrypted,
                 phase="linking" if linking_user is not None else "ready",
                 target_user_id=linking_user.id if linking_user is not None else None, nonce_hash=None, code_verifier=None,
                 auth_version=user.auth_version if user else None,
                 expires_at=now() + timedelta(seconds=FLOW_TTL_SECONDS)))
        await session.commit()
        if not result.rowcount:
            return failed_redirect(source, "expired")
        response = RedirectResponse(security.frontend_origin() + f"/auth/{provider.key}/complete", status_code=303)
        return response


    def email_challenge(request, attempt):
        return OAuthEmailChallenge(csrf_token=security.csrf_token(provider.key, browser_token(request)),
                                   **signup_codes.details(attempt))


    async def create_account(session, attempt):
        avatar = await profile.import_avatar(attempt.picture_url, validate_url=provider.allowed_picture_url)
        user = await profile.create_user(session, email=attempt.email, first_name=attempt.first_name or "",
            last_name=attempt.last_name or "", avatar=avatar, password_hash=attempt.password_hash,
            username_seed=attempt.username_seed, is_verified=True)
        user.terms_version = attempt.terms_version
        user.privacy_version = attempt.privacy_version
        user.policies_accepted_at = attempt.policies_accepted_at
        link = OAuthLink(user_id=user.id, provider=provider.key, provider_user_id=attempt.subject)
        provider.store_credential(link, attempt.provider_credential)
        session.add(link)
        return user, link


    async def email_attempt(request, session):
        require_csrf(request)
        attempt = await ready_attempt(request, session, lock=True)
        if attempt.phase != "email_pending":
            raise HTTPException(409, "Email verification is not pending. Restart sign-in.")
        if attempt.attempts >= settings.TWO_FACTOR_MAX_ATTEMPTS:
            raise HTTPException(429, "Too many incorrect codes. Start sign-in again later.")
        if await invalidated_oauth_attempt(session, provider.key, attempt.subject, attempt.started_at):
            raise HTTPException(409, "Account security changed. Restart sign-in.")
        return attempt


    @router.post("/email/resend", response_model=OAuthEmailChallenge, dependencies=[Depends(source_limit)])
    async def resend_email(request: Request, session: AsyncSession = Depends(get_db)):
        attempt = await email_attempt(request, session)
        delivered = await signup_codes.send(session, attempt, purpose="oauth-signup:" + provider.key)
        await session.commit()
        if not delivered:
            raise HTTPException(503, "Could not send your verification code. Please retry later.",
                headers={"Retry-After": str(settings.EMAIL_CODE_RESEND_SECONDS)})
        return email_challenge(request, attempt)


    @router.post("/email/verify", response_model=TokenResponse, dependencies=[Depends(source_limit)])
    async def verify_email(payload: RegistrationCode, request: Request, response: Response,
                           session: AsyncSession = Depends(get_db)):
        attempt = await email_attempt(request, session)
        if (attempt.policies_accepted_at is None or attempt.terms_version != TERMS_VERSION
                or attempt.privacy_version != PRIVACY_VERSION):
            raise HTTPException(409, "Policies changed. Restart sign-in to review them.")
        await signup_codes.verify(session, attempt, payload.code, purpose="oauth-signup:" + provider.key)
        if await email_exists(session, attempt.email) or await linked_user(session, attempt.subject) is not None:
            raise HTTPException(409, "An account or provider link now exists. Restart sign-in using your existing account.")
        if provider.retains_credential and not attempt.provider_credential:
            raise HTTPException(409, "Provider connection is incomplete. Restart sign-in.")
        try:
            user, _ = await create_account(session, attempt)
            tokens = await two_factor.complete_primary(session, user,
                ["oauth:" + provider.key, "pwd", "email_verification"], request, response)
            await session.delete(attempt)
            await session.commit()
        except (IntegrityError, ValueError):
            await session.rollback()
            raise HTTPException(409, "Account creation conflicted with another request. Restart sign-in.") from None
        return session_response(response, tokens)


    @router.get("/session", response_model=OAuthSession | OAuthEmailChallenge, dependencies=[Depends(source_limit)])
    async def current_session(request: Request, session: AsyncSession = Depends(get_db)):
        attempt = await ready_attempt(request, session)
        if attempt.phase == "email_pending":
            return email_challenge(request, attempt)
        user = await completion_user(session, attempt)
        mode = ("link_account" if attempt.phase == "linking" else "register" if user is None
                else "set_password" if user.password_hash is None else "sign_in")
        return OAuthSession(csrf_token=security.csrf_token(provider.key, browser_token(request)), mode=mode)


    @router.post("/finish", response_model=TokenResponse | ChallengeResponse | OAuthEmailChallenge, dependencies=[Depends(source_limit)])
    async def finish(request: Request, response: Response, payload: OAuthFinish | None = None,
                     session: AsyncSession = Depends(get_db)):
        require_configuration()
        require_csrf(request)
        attempt = await ready_attempt(request, session)
        user = await completion_user(session, attempt, lock=True)
        attempt = await ready_attempt(request, session, lock=True)
        if attempt.phase == "email_pending":
            # A retry/restoration must not change the saved password or send another code.
            return email_challenge(request, attempt)
        if await invalidated_oauth_attempt(session, provider.key, attempt.subject, attempt.started_at):
            raise HTTPException(409, f"Please start a new {provider.label} sign-in after account deletion.")
        if user is None:
            require_policy_acceptance(payload)
        if user is None and not attempt.email:
            raise HTTPException(400, "An email is required to create an account. Use another sign-in method.")
        if user is None and await email_exists(session, attempt.email):
            raise HTTPException(409, "An account already uses this email. Use your existing sign-in method.")
        if user is not None and (attempt.auth_version != user.auth_version or
                (user.auth_changed_at is not None and utc(attempt.started_at) <= utc(user.auth_changed_at))):
            raise HTTPException(409, "Account security changed. Please restart sign-in.")
        if user is not None and user.is_2fa_enabled and user.password_hash is None:
            raise HTTPException(409, "Account security configuration requires repair.")
        if user is not None and await has_active_deletion(session, user.id):
            raise HTTPException(409, "Account deletion is in progress. Return to your profile to finish cleanup.")
        link = None
        if provider.retains_credential:
            link = (await session.execute(select(OAuthLink).where(OAuthLink.provider == provider.key,
                    OAuthLink.provider_user_id == attempt.subject))).scalar_one_or_none()
        if provider.retains_credential and not attempt.provider_credential and not provider.stored_credential(link):
            raise HTTPException(409, f"{provider.label} connection setup is incomplete. Please restart {provider.label} sign-in.")
        is_linking = attempt.phase == "linking"
        password_hash = None
        if is_linking:
            if payload is not None and payload.password_confirm is not None:
                raise HTTPException(400, "Enter your existing password, without a password confirmation.")
            await linking.verify_password_for_link(session, user, attempt, payload.password if payload else None)
        elif user is None or user.password_hash is None:
            if payload is None or not payload.password:
                raise HTTPException(400, "Choose a Nightflex password to continue.")
            if payload.password != payload.password_confirm:
                raise HTTPException(400, "Passwords do not match.")
            try:
                validate_new_password(payload.password)
            except ValueError as exc:
                raise HTTPException(400, str(exc)) from exc
            if user is None:
                if not attempt.email_verified:
                    email_codes.available()
                await quota(session, "registration-start:" + attempt.email.lower(), settings.EMAIL_CODE_SEND_LIMIT)
            password_hash = await asyncio.to_thread(hash_password, payload.password)
        elif payload is not None and (payload.password is not None or payload.password_confirm is not None):
            raise HTTPException(409, f"A password is already set. Restart {provider.label} sign-in to continue.")
        try:
            if user is None:
                attempt.password_hash = password_hash
                attempt.terms_version = payload.terms_version
                attempt.privacy_version = payload.privacy_version
                attempt.policies_accepted_at = now()
                if not attempt.email_verified:
                    attempt.phase = "email_pending"
                    attempt.expires_at = min(utc(attempt.expires_at), now() + timedelta(seconds=settings.EMAIL_CHALLENGE_TTL_SECONDS))
                    delivered = await signup_codes.send(session, attempt, purpose="oauth-signup:" + provider.key)
                    # Commit the draft/cooldown even on delivery failure so it can be restored/resend.
                    await session.commit()
                    if not delivered:
                        raise HTTPException(503, "Could not send your verification code. Restore verification and retry sending.",
                            headers={"Retry-After": str(settings.EMAIL_CODE_RESEND_SECONDS)})
                    response.status_code = 202
                    return email_challenge(request, attempt)
                user, link = await create_account(session, attempt)
            elif password_hash is not None:
                user.password_hash = password_hash
            if is_linking and not user.is_2fa_enabled:
                link = await linking.save_connection(session, user, provider.key, attempt.subject, attempt.provider_credential)
            elif link is not None and not user.is_2fa_enabled:
                provider.store_credential(link, attempt.provider_credential)
            methods = ["oauth:" + provider.key] + (["pwd"] if is_linking else [])
            tokens = await two_factor.complete_primary(session, user, methods, request, response,
                provider=provider.key, credential=attempt.provider_credential, subject=attempt.subject,
                link_pending=is_linking)
            await session.delete(attempt)
            # Account, provider link, handoff and session/challenge commit together.
            await two_factor.commit(session)
        except IntegrityError:
            await session.rollback()
            raise HTTPException(409, "The account was registered in another sign-in attempt. Please restart sign-in.")
        except ValueError:
            await session.rollback()
            raise HTTPException(409, "Could not create your account. Please restart sign-in.")
        return session_response(response, tokens) if isinstance(tokens, IssuedSession) else tokens


    @router.post("/cancel", status_code=204, dependencies=[Depends(source_limit)])
    async def cancel(request: Request, response: Response, session: AsyncSession = Depends(get_db)):
        require_csrf(request)
        # Use the same account-before-attempt lock order as completion.
        attempt = await session.scalar(select(OAuthLoginAttempt).where(
            OAuthLoginAttempt.provider == provider.key,
            OAuthLoginAttempt.browser_hash == hash_token(browser_token(request)),
            OAuthLoginAttempt.source != "connection"))
        if attempt is not None:
            if attempt.target_user_id is not None:
                await two_factor.lock_user(session, attempt.target_user_id)
            await session.execute(delete(OAuthLoginAttempt).where(OAuthLoginAttempt.id == attempt.id))
            await session.commit()


    if provider.retains_credential:
        @router.post("/connection/start", dependencies=[Depends(source_limit)])
        async def start_connection(payload: SensitiveRequest, request: Request, response: Response,
                                   user: User = Depends(get_current_user), session: AsyncSession = Depends(get_db)):
            require_configuration()
            provider.prepare()
            if not provider.allowed_origin(request.headers.get("origin")):
                raise HTTPException(403, "Invalid connection request.")
            link = (await session.execute(select(OAuthLink).where(OAuthLink.user_id == user.id,
                                        OAuthLink.provider == provider.key))).scalar_one_or_none()
            if link is None:
                raise HTTPException(400, f"This account is not linked to {provider.label}.")
            if await has_active_deletion(session, user.id):
                raise HTTPException(409, "Account deletion is in progress. Retry cleanup first.")
            await two_factor.verify_sensitive(session, user, payload.password, payload.second_factor, purpose="connection")
            browser, url = await create_attempt(request, session, source="connection",
                                                target_user_id=user.id, consent=True, auth_version=user.auth_version)
            await two_factor.commit(session)
            set_cookie(response, browser)
            return {"authorization_url": url}

    return router
