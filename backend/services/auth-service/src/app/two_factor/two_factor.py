import asyncio
import hmac
import logging
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError

from src.app.auth.auth import Authentication, issue_token_pair
from src.app.profile.deletion_state import has_active_deletion
from src.core.two_factor import crypto as crypto
from src.core.config import settings
from src.core.shared.rate_limit import quota
from src.core.shared.tokens import generate_opaque_token, hash_token
from src.core.auth.passwords import verify_password
from src.models.auth.refresh_token import RefreshToken
from src.models.auth.password_reset_token import PasswordResetToken
from src.models.two_factor_operation import AuthenticationThrottle, TwoFactorOperation
from src.models.profile.user import User

logger = logging.getLogger("uvicorn.error").getChild(__name__)


async def lock_user(session, user_id, expected_version=None):
    user = (
        await session.execute(
            select(User).where(User.id == user_id).with_for_update().execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if user is None or (expected_version is not None and user.auth_version != expected_version):
        raise HTTPException(401, "Please sign in again.")
    return user


async def available(session, user):
    if await has_active_deletion(session, user.id):
        raise HTTPException(409, "Account deletion is in progress.")


def event(session, user, name):
    session.info.setdefault("security_events", []).append((str(user.id), user.email, name))


async def commit(session):
    await session.commit()
    from src.core.infra.mailer import send_security_email
    for user_id, email, name in session.info.pop("security_events", []):
        logger.info("account_security event=%s user_id=%s", name, user_id)
        if name != "two_factor_login":
            await send_security_email(email, name)


async def failed(session, user, operation=None):
    if operation is not None:
        operation.attempts += 1
        if operation.attempts >= settings.TWO_FACTOR_MAX_ATTEMPTS:
            operation.consumed_at = crypto.now()
    await quota(session, "failure:" + str(user.id), settings.TWO_FACTOR_ACCOUNT_LIMIT)
    await session.commit()
    logger.info("account_security event=verification_failed user_id=%s", user.id)
    if operation is not None and operation.consumed_at is not None:
        raise HTTPException(410, "Verification attempts exhausted. Start again.")
    raise HTTPException(400, "Incorrect verification. Try again.")


async def verify_factor(session, user, proof, operation=None, *, purpose=None, target_email=None):
    await quota(session, "failure:" + str(user.id), settings.TWO_FACTOR_ACCOUNT_LIMIT, charge=False)
    if not user.is_2fa_enabled or proof is None:
        await failed(session, user, operation)
    if proof.method == "email_code":
        from src.app.two_factor import email_codes
        if user.two_factor_method != "email":
            await failed(session, user, operation)
        if operation is None:
            if not proof.challenge_token or not purpose:
                await failed(session, user)
            _, operation = await get_operation(session, proof.challenge_token, purpose, user)
        if purpose and (operation.purpose != purpose or operation.target_email != target_email):
            await failed(session, user, operation)
        await email_codes.verify(session, user, operation, proof.code)
        return "email_code"
    await failed(session, user, operation)


async def verify_sensitive(
    session, user, password, proof=None, *, purpose=None, target_email=None, require_factor=True, allow_deletion=False
):
    await quota(session, "failure:" + str(user.id), settings.TWO_FACTOR_ACCOUNT_LIMIT, charge=False)
    user_id, version, encoded = user.id, user.auth_version, user.password_hash
    await session.commit()
    valid = bool(password and encoded) and await asyncio.to_thread(verify_password, password, encoded)
    user = await lock_user(session, user_id, version)
    if user.password_hash != encoded:
        raise HTTPException(409, "Account security changed. Please try again.")
    if not allow_deletion:
        await available(session, user)
    await quota(session, "failure:" + str(user.id), settings.TWO_FACTOR_ACCOUNT_LIMIT, charge=False)
    if not valid:
        await failed(session, user)
    methods = ["pwd"]
    if user.is_2fa_enabled and require_factor:
        methods.append(await verify_factor(session, user, proof, purpose=purpose, target_email=target_email))
    return methods


async def invalidate(session, user):
    user.auth_version += 1
    user.auth_changed_at = crypto.now()
    await session.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used.is_(False))
        .values(used=True)
    )
    await session.execute(update(RefreshToken).where(RefreshToken.user_id == user.id).values(revoked=True))
    await session.execute(delete(TwoFactorOperation).where(TwoFactorOperation.user_id == user.id))


async def cleanup(session):
    at = crypto.now()
    for model, column in (
        (TwoFactorOperation, TwoFactorOperation.id),
        (AuthenticationThrottle, AuthenticationThrottle.key),
    ):
        ids = select(column).where(model.expires_at <= at).limit(100)
        await session.execute(delete(model).where(column.in_(ids)))


async def create_operation(session, user, purpose, methods, *, browser=None):
    await quota(session, "create:" + str(user.id), settings.TWO_FACTOR_OPERATION_LIMIT)
    await cleanup(session)
    if purpose != "login":
        await session.execute(
            delete(TwoFactorOperation).where(
                TwoFactorOperation.user_id == user.id, TwoFactorOperation.purpose == purpose
            )
        )
    plain = generate_opaque_token()
    operation = TwoFactorOperation(
        user_id=user.id,
        purpose=purpose,
        token_hash=hash_token(plain),
        browser_hash=hash_token(browser) if browser else None,
        auth_version=user.auth_version,
        methods=",".join(methods),
        authenticated_at=crypto.now(),
        expires_at=crypto.now() + timedelta(seconds=settings.TWO_FACTOR_TTL_SECONDS),
        attempts=0,
    )
    session.add(operation)
    await session.flush()
    return plain, operation


async def get_operation(session, plain, purpose, user=None):
    candidate = (
        await session.execute(select(TwoFactorOperation).where(TwoFactorOperation.token_hash == hash_token(plain)))
    ).scalar_one_or_none()
    if candidate is None or (user is not None and candidate.user_id != user.id):
        raise HTTPException(410, "Verification is no longer valid. Start again.")
    if user is None:
        user = await lock_user(session, candidate.user_id)
    operation = (
        await session.execute(
            select(TwoFactorOperation)
            .where(TwoFactorOperation.id == candidate.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).scalar_one_or_none()
    if (
        operation is None
        or operation.purpose != purpose
        or operation.consumed_at is not None
        or crypto.utc(operation.expires_at) <= crypto.now()
        or operation.auth_version != user.auth_version
        or operation.attempts >= settings.TWO_FACTOR_MAX_ATTEMPTS
    ):
        raise HTTPException(410, "Verification is no longer valid. Start again.")
    password_login = (
        purpose == "login"
        and operation.methods == "pwd"
        and operation.provider is None
        and operation.provider_subject is None
        and not operation.provider_credential
        and not operation.oauth_link_pending
    )
    if purpose != "deletion" and not password_login:
        await available(session, user)
    return user, operation


async def finish_login(session, token, proof, browser):
    user, operation = await get_operation(session, token, "login")
    if not browser or not hmac.compare_digest(operation.browser_hash or "", hash_token(browser)):
        raise HTTPException(403, "Invalid sign-in request.")
    method = await verify_factor(session, user, proof, operation)
    if operation.oauth_link_pending:
        from src.app.oauth.linking import save_connection
        from src.app.profile.delete_account import invalidated_oauth_attempt
        if "pwd" not in operation.methods.split(",") or await invalidated_oauth_attempt(
            session, operation.provider, operation.provider_subject, operation.authenticated_at
        ):
            raise HTTPException(409, "Please restart provider sign-in.")
        try:
            await save_connection(
                session, user, operation.provider, operation.provider_subject, operation.provider_credential
            )
        except IntegrityError:
            await session.rollback()
            raise HTTPException(409, "The provider connection changed. Please restart sign-in.") from None
        operation.oauth_link_pending = False
        operation.provider_credential = None
    elif operation.provider_credential:
        from src.app.oauth.registry import PROVIDERS
        from src.models.oauth.oauth_link import OAuthLink
        link = await session.scalar(
            select(OAuthLink).where(
                OAuthLink.user_id == user.id,
                OAuthLink.provider == operation.provider,
                OAuthLink.provider_user_id == operation.provider_subject,
            )
        )
        if link is None:
            raise HTTPException(409, "The provider connection changed. Please restart sign-in.")
        PROVIDERS[operation.provider].store_credential(link, operation.provider_credential)
        operation.provider_credential = None
    operation.consumed_at = crypto.now()
    tokens = await issue_token_pair(
        session,
        user,
        Authentication.fresh(user, operation.methods.split(",") + [method], crypto.utc(operation.authenticated_at)),
    )
    event(session, user, "two_factor_login")
    await commit(session)
    return tokens


async def disable(session, user, claims, payload):
    await available(session, user)
    if not user.is_2fa_enabled:
        raise HTTPException(409, "Two-factor authentication is not enabled.")
    methods = await verify_sensitive(session, user, payload.password, require_factor=False)
    authentication = continued_authentication(user, methods, claims["auth_time"])
    user.is_2fa_enabled = False
    user.two_factor_method = None
    user.two_factor_enabled_at = None
    await invalidate(session, user)
    tokens = await issue_token_pair(session, user, Authentication.fresh(user, methods, authentication.authenticated_at))
    event(session, user, "two_factor_disabled")
    await commit(session)
    return tokens


async def complete_primary(
    session, user, methods, request, response, *, provider=None, credential=None, subject=None, link_pending=False
):
    from src.core.two_factor.challenge_cookie import set_browser, csrf
    from src.schemas.two_factor import ChallengeResponse
    if methods != ["pwd"] or provider is not None or subject is not None or credential is not None or link_pending:
        await available(session, user)
    if not user.is_2fa_enabled:
        return await issue_token_pair(session, user, Authentication.fresh(user, methods))
    browser = generate_opaque_token()
    if user.two_factor_method == "email":
        from src.app.two_factor import email_codes
        token, operation = await email_codes.create(
            session, user, "login", methods, browser=browser, provider=provider,
            subject=subject, credential=credential, link_pending=link_pending,
        )
    else:
        raise HTTPException(409, "Unsupported two-factor method. Please contact support.")
    set_browser(response, browser)
    response.status_code = 202
    details = email_codes.result(token, operation)
    return ChallengeResponse(**details.model_dump(), methods=["email_code"], csrf_token=csrf(browser))


def continued_authentication(user, methods, timestamp):
    try:
        authentication = Authentication.fresh(user, methods, datetime.fromtimestamp(timestamp, timezone.utc))
    except (OverflowError, OSError, ValueError, TypeError):
        raise HTTPException(401, "Please sign in again.") from None
    if authentication.absolute_expires_at <= crypto.now():
        raise HTTPException(401, "Please sign in again.")
    return authentication


async def enable_email(session, user, claims):
    from src.app.two_factor import email_codes
    await available(session, user)
    if not settings.TWO_FACTOR_ENROLLMENT_ENABLED:
        raise HTTPException(503, "Email verification enrollment is not available yet.")
    if user.two_factor_method == "email":
        raise HTTPException(409, "Email verification is already enabled.")
    email_codes.available()
    methods = [method for method in claims["amr"] if method not in {"email_code", "2fa_setup"}] + ["2fa_setup"]
    authentication = continued_authentication(user, methods, claims["auth_time"])
    user.is_2fa_enabled = True
    user.two_factor_method = "email"
    user.two_factor_enabled_at = crypto.now()
    await invalidate(session, user)
    tokens = await issue_token_pair(session, user, Authentication.fresh(user, methods, authentication.authenticated_at))
    event(session, user, "two_factor_enabled")
    await commit(session)
    return tokens
