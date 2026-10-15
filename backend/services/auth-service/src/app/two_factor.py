"""Shared second-factor lifecycle. Mutations are serialized by the account lock."""
import asyncio
import hmac
import logging
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError

from src.app.auth import Authentication, issue_token_pair
from src.app.deletion_state import has_active_deletion
from src.core import two_factor as crypto
from src.core.config import settings
from src.core.rate_limit import quota
from src.core.security import generate_opaque_token, hash_token, verify_password
from src.models.refresh_token import RefreshToken
from src.models.password_reset_token import PasswordResetToken
from src.models.two_factor_operation import AuthenticationThrottle, TwoFactorOperation
from src.models.user import User

logger = logging.getLogger("uvicorn.error").getChild(__name__)


async def lock_user(session, user_id, expected_version=None):
    user = (await session.execute(select(User).where(User.id == user_id).with_for_update()
                                 .execution_options(populate_existing=True))).scalar_one_or_none()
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
    from src.core.email import send_security_email
    for user_id, email, name in session.info.pop("security_events", []):
        logger.info("account_security event=%s user_id=%s", name, user_id)
        # Notify only committed security changes; ordinary logins remain quiet.
        if name != "two_factor_login":
            await send_security_email(email, name)


async def failed(session, user, operation=None):
    if operation is not None:
        operation.attempts += 1
        if operation.attempts >= settings.TWO_FACTOR_MAX_ATTEMPTS:
            operation.consumed_at = crypto.now()
    # Call before unrelated writes: failure state must survive the HTTP error.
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
        from src.app import email_codes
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
    if proof.method == "totp":
        if user.two_factor_method != "totp":
            await failed(session, user, operation)
        step = crypto.matching_step(crypto.decrypt(user.two_factor_secret), proof.code, user.two_factor_last_step)
        if step is None:
            await failed(session, user, operation)
        user.two_factor_last_step = step
        return "otp"
    await failed(session, user, operation)


async def verify_management_password(session, user, password):
    await quota(session, "failure:" + str(user.id), settings.TWO_FACTOR_ACCOUNT_LIMIT, charge=False)
    if not password or user.password_hash is None or not await asyncio.to_thread(verify_password, password, user.password_hash):
        await failed(session, user)


async def verify_sensitive(session, user, password, proof=None, *, purpose=None, target_email=None):
    await verify_management_password(session, user, password)
    methods = ["pwd"]
    if user.is_2fa_enabled:
        methods.append(await verify_factor(session, user, proof, purpose=purpose, target_email=target_email))
    return methods


async def invalidate(session, user):
    user.auth_version += 1
    user.auth_changed_at = crypto.now()
    await session.execute(update(PasswordResetToken).where(PasswordResetToken.user_id == user.id,
                                                         PasswordResetToken.used.is_(False)).values(used=True))
    await session.execute(update(RefreshToken).where(RefreshToken.user_id == user.id).values(revoked=True))
    await session.execute(delete(TwoFactorOperation).where(TwoFactorOperation.user_id == user.id))


async def cleanup(session):
    at = crypto.now()
    for model, column in ((TwoFactorOperation, TwoFactorOperation.id), (AuthenticationThrottle, AuthenticationThrottle.key)):
        ids = select(column).where(model.expires_at <= at).limit(100)
        await session.execute(delete(model).where(column.in_(ids)))


async def create_operation(session, user, purpose, methods, *, browser=None):
    await quota(session, "create:" + str(user.id), settings.TWO_FACTOR_OPERATION_LIMIT)
    await cleanup(session)
    if purpose != "login":
        await session.execute(delete(TwoFactorOperation).where(TwoFactorOperation.user_id == user.id,
                                                              TwoFactorOperation.purpose == purpose))
    plain = generate_opaque_token()
    operation = TwoFactorOperation(user_id=user.id, purpose=purpose, token_hash=hash_token(plain),
        browser_hash=hash_token(browser) if browser else None, auth_version=user.auth_version,
        methods=",".join(methods), authenticated_at=crypto.now(),
        expires_at=crypto.now() + timedelta(seconds=settings.TWO_FACTOR_TTL_SECONDS), attempts=0)
    session.add(operation)
    await session.flush()
    return plain, operation


async def get_operation(session, plain, purpose, user=None):
    candidate = (await session.execute(select(TwoFactorOperation).where(TwoFactorOperation.token_hash == hash_token(plain)))).scalar_one_or_none()
    if candidate is None or (user is not None and candidate.user_id != user.id):
        raise HTTPException(410, "Verification is no longer valid. Start again.")
    if user is None:
        user = await lock_user(session, candidate.user_id)
    operation = (await session.execute(select(TwoFactorOperation).where(TwoFactorOperation.id == candidate.id)
                .with_for_update().execution_options(populate_existing=True))).scalar_one_or_none()
    if (operation is None or operation.purpose != purpose or operation.consumed_at is not None
            or crypto.utc(operation.expires_at) <= crypto.now() or operation.auth_version != user.auth_version
            or operation.attempts >= settings.TWO_FACTOR_MAX_ATTEMPTS):
        raise HTTPException(410, "Verification is no longer valid. Start again.")
    password_login = (purpose == "login" and operation.methods == "pwd"
                      and operation.provider is None and operation.provider_subject is None
                      and not operation.provider_credential and not operation.oauth_link_pending)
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
        from src.app.account_deletion import invalidated_oauth_attempt
        if "pwd" not in operation.methods.split(",") or await invalidated_oauth_attempt(
                session, operation.provider, operation.provider_subject, operation.authenticated_at):
            raise HTTPException(409, "Please restart provider sign-in.")
        try:
            await save_connection(session, user, operation.provider, operation.provider_subject, operation.provider_credential)
        except IntegrityError:
            await session.rollback()
            raise HTTPException(409, "The provider connection changed. Please restart sign-in.") from None
        operation.oauth_link_pending = False
        operation.provider_credential = None
    elif operation.provider_credential:
        from src.app.oauth.providers import PROVIDERS
        from src.models.oauth_link import OAuthLink
        link = await session.scalar(select(OAuthLink).where(OAuthLink.user_id == user.id,
            OAuthLink.provider == operation.provider, OAuthLink.provider_user_id == operation.provider_subject))
        if link is None:
            raise HTTPException(409, "The provider connection changed. Please restart sign-in.")
        PROVIDERS[operation.provider].store_credential(link, operation.provider_credential)
        operation.provider_credential = None
    operation.consumed_at = crypto.now()
    tokens = await issue_token_pair(session, user, Authentication.fresh(user,
        operation.methods.split(",") + [method], crypto.utc(operation.authenticated_at)))
    event(session, user, "two_factor_login")
    await commit(session)
    return tokens


async def disable(session, user, claims, payload):
    await available(session, user)
    if not user.is_2fa_enabled:
        raise HTTPException(409, "Two-factor authentication is not enabled.")
    await verify_management_password(session, user, payload.password)
    methods = ["pwd"]
    authentication = continued_authentication(user, methods, claims["auth_time"])
    user.is_2fa_enabled = False
    user.two_factor_method = None
    user.two_factor_secret = None
    user.two_factor_last_step = None
    user.two_factor_enabled_at = None
    await invalidate(session, user)
    tokens = await issue_token_pair(session, user, Authentication.fresh(user, methods, authentication.authenticated_at))
    event(session, user, "two_factor_disabled")
    await commit(session)
    return tokens


async def complete_primary(session, user, methods, request, response, *, provider=None, credential=None, subject=None, link_pending=False):
    from src.core.two_factor_browser import set_browser, csrf
    from src.schemas.two_factor import ChallengeResponse
    # Password + the enrolled factor can recover cleanup access. OAuth cannot.
    # Gateway/profile authorization still blocks ordinary use during deletion.
    if methods != ["pwd"] or provider is not None or subject is not None or credential is not None or link_pending:
        await available(session, user)
    if not user.is_2fa_enabled:
        return await issue_token_pair(session, user, Authentication.fresh(user, methods))
    browser = generate_opaque_token()
    if user.two_factor_method == "email":
        from src.app import email_codes
        token, operation = await email_codes.create(session, user, "login", methods, browser=browser)
    else:
        token, operation = await create_operation(session, user, "login", methods, browser=browser)
    operation.oauth_link_pending = link_pending
    operation.provider = provider
    operation.provider_subject = subject
    operation.provider_credential = credential
    set_browser(response, browser)
    response.status_code = 202
    if user.two_factor_method == "email":
        details = email_codes.result(token, operation)
        return ChallengeResponse(**details.model_dump(), methods=["email_code"], csrf_token=csrf(browser))
    return ChallengeResponse(challenge_token=token, expires_in=settings.TWO_FACTOR_TTL_SECONDS, csrf_token=csrf(browser))


def continued_authentication(user, methods, timestamp):
    # A security-setting change must not extend the session's original deadline.
    try:
        authentication = Authentication.fresh(user, methods, datetime.fromtimestamp(timestamp, timezone.utc))
    except (OverflowError, OSError, ValueError, TypeError):
        raise HTTPException(401, "Please sign in again.") from None
    if authentication.absolute_expires_at <= crypto.now():
        raise HTTPException(401, "Please sign in again.")
    return authentication


async def start_email_enrollment(session, user, claims):
    from src.app import email_codes
    await available(session, user)
    if not settings.TWO_FACTOR_ENROLLMENT_ENABLED:
        raise HTTPException(503, "Email verification enrollment is not available yet.")
    if user.two_factor_method == "email":
        raise HTTPException(409, "Email verification is already enabled.")
    email_codes.available()
    methods = claims["amr"]
    authentication = continued_authentication(user, methods, claims["auth_time"])
    token, operation = await email_codes.create(session, user, "enrollment", methods)
    operation.authenticated_at = authentication.authenticated_at
    await session.commit()
    return email_codes.result(token, operation)


async def confirm_email_enrollment(session, user, payload):
    from src.app import email_codes
    _, operation = await get_operation(session, payload.challenge_token, "enrollment", user)
    if user.two_factor_method == "email":
        raise HTTPException(409, "Email verification is already enabled.")
    methods = operation.methods.split(",")
    if not {"pwd", "oauth:google", "oauth:facebook", "oauth:42"}.intersection(methods):
        raise HTTPException(410, "Restart enrollment and verify your current protection.")
    methods = [method for method in methods if method not in {"otp", "email_code"}] + ["email_code"]
    authentication = continued_authentication(user, methods, int(crypto.utc(operation.authenticated_at).timestamp()))
    await email_codes.verify(session, user, operation, payload.code)
    replacing = user.two_factor_method == "totp"
    user.is_2fa_enabled = True
    user.two_factor_method = "email"
    user.two_factor_secret = None
    user.two_factor_last_step = None
    user.two_factor_enabled_at = crypto.now()
    await invalidate(session, user)
    tokens = await issue_token_pair(session, user, Authentication.fresh(user, methods, authentication.authenticated_at))
    event(session, user, "two_factor_replaced" if replacing else "two_factor_enabled")
    await commit(session)
    return tokens
