from src.core.shared.rate_limit import quota
from src.core.shared.email_delivery import check_email_domain
import asyncio
import hmac
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError

from src.app.two_factor import email_codes
from src.app.auth import signup_codes
from src.app.auth.auth import Authentication, issue_token_pair
from src.core.browser import browser_security as security
from src.core.auth import session_cookie
from src.core.config import settings
from src.core.shared.tokens import generate_opaque_token, hash_token
from src.core.auth.passwords import hash_password
from src.core.shared.clock import now, utc
from src.models.auth.pending_registration import PendingRegistration
from src.models.profile.user import User
from src.schemas.legal import require_policy_acceptance, TERMS_VERSION, PRIVACY_VERSION
from src.schemas.auth.register import RegistrationDetails, RegistrationSession

COOKIE = "nightflex_registration"
PATH = "/api/v1/auth/register"
HINT_COOKIE = "registration_hint"


def cookie(response, browser):
    secure = security.frontend_origin().startswith("https:")
    response.set_cookie(
        COOKIE,
        browser,
        path=PATH,
        max_age=settings.EMAIL_CHALLENGE_TTL_SECONDS,
        httponly=True,
        secure=secure,
        samesite="lax",
    )
    response.set_cookie(
        HINT_COOKIE, "1", path="/", max_age=settings.EMAIL_CHALLENGE_TTL_SECONDS,
        httponly=False, secure=secure, samesite="lax",
    )


def clear_cookie(response):
    secure = security.frontend_origin().startswith("https:")
    response.delete_cookie(COOKIE, path=PATH, httponly=True, secure=secure, samesite="lax")
    response.delete_cookie(HINT_COOKIE, path="/", httponly=False, secure=secure, samesite="lax")


def browser(request, *, csrf=False):
    value = request.cookies.get(COOKIE, "")
    if not 32 <= len(value) <= 128:
        raise HTTPException(404, "No pending registration. Please start again.")
    if csrf:
        session_cookie.check_origin(request)
        supplied = request.headers.get("x-registration-csrf", "")
        if not supplied.isascii() or not hmac.compare_digest(supplied, security.csrf_token("registration", value)):
            raise HTTPException(403, "Invalid registration request.")
    return value


async def pending(session, request, *, lock=False):
    value = browser(request, csrf=lock)
    query = select(PendingRegistration).where(PendingRegistration.browser_hash == hash_token(value))
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    attempt = await session.scalar(query)
    if attempt is None or utc(attempt.expires_at) <= now():
        raise HTTPException(410, "Registration expired. Please start again.")
    if lock and attempt.attempts >= settings.TWO_FACTOR_MAX_ATTEMPTS:
        raise HTTPException(429, "Too many incorrect codes. Cancel registration and try again later.")
    return attempt


def result(attempt, value):
    return RegistrationSession(
        csrf_token=security.csrf_token("registration", value),
        **signup_codes.details(attempt),
        registration=RegistrationDetails.model_validate(attempt)
    )


async def available_identity(session, email, username):
    exists = await session.scalar(
        select(User.id).where(or_(func.lower(User.email) == email.lower(), User.username == username)).limit(1)
    )
    if exists is not None:
        raise HTTPException(409, "Email or username already exists. Sign in or choose different registration details.")


async def start(session, payload, request):
    require_policy_acceptance(payload)
    email_codes.available()
    email = str(payload.email).lower()
    await check_email_domain(email)
    await available_identity(session, email, payload.username)
    await quota(session, "registration-start:" + email, settings.EMAIL_CODE_SEND_LIMIT)
    await session.commit()
    password_hash = await asyncio.to_thread(hash_password, payload.password)
    expired = select(PendingRegistration.id).where(PendingRegistration.expires_at <= now()).limit(100)
    await session.execute(delete(PendingRegistration).where(PendingRegistration.id.in_(expired)))
    previous = request.cookies.get(COOKIE)
    previous_attempt = None
    if previous:
        previous_attempt = await session.scalar(
            select(PendingRegistration)
            .where(PendingRegistration.browser_hash == hash_token(previous))
            .with_for_update()
        )
    value = generate_opaque_token()
    attempt = PendingRegistration(
        browser_hash=hash_token(value),
        email=email,
        username=payload.username,
        first_name=payload.first_name,
        last_name=payload.last_name,
        password_hash=password_hash,
        terms_version=payload.terms_version,
        privacy_version=payload.privacy_version,
        policies_accepted_at=now(),
        expires_at=now() + timedelta(seconds=settings.EMAIL_CHALLENGE_TTL_SECONDS),
    )
    session.add(attempt)
    await session.flush()
    if not await signup_codes.send(session, attempt):
        await session.delete(attempt)
        await session.commit()
        raise HTTPException(503, "Could not send your registration code. Please try again later.")
    if previous_attempt is not None:
        await session.delete(previous_attempt)
    await session.commit()
    return attempt, value


async def verify(session, request, code):
    attempt = await pending(session, request, lock=True)
    if (
        attempt.policies_accepted_at is None
        or attempt.terms_version != TERMS_VERSION
        or attempt.privacy_version != PRIVACY_VERSION
    ):
        raise HTTPException(400, "Cancel this registration and start again to review and accept the current policies.")
    await signup_codes.verify(session, attempt, code)
    await available_identity(session, attempt.email, attempt.username)
    user = User(
        email=attempt.email,
        username=attempt.username,
        first_name=attempt.first_name,
        last_name=attempt.last_name,
        password_hash=attempt.password_hash,
        is_verified=True,
        terms_version=attempt.terms_version,
        privacy_version=attempt.privacy_version,
        policies_accepted_at=attempt.policies_accepted_at,
    )
    try:
        session.add(user)
        await session.flush()
        tokens = await issue_token_pair(session, user, Authentication.fresh(user, ["pwd", "email_verification"]))
        await session.delete(attempt)
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise HTTPException(
            409, "Email or username was just registered. Sign in or start again with different details."
        ) from None
    return tokens
