"""Purpose-bound email codes. Callers hold the account and operation locks."""
from src.core.shared.rate_limit import quota
import hmac
import secrets
from datetime import timedelta

from fastapi import HTTPException

from src.core.two_factor import crypto as crypto
from src.core.config import settings
from src.core.email_code_digest import digest as protected_digest
from src.core.infra.mailer import email_available, send_verification_code
from src.schemas.two_factor.two_factor import EmailChallengeResponse


def available():
    if not email_available():
        raise HTTPException(503, "Email verification is unavailable. Please try again later.")
    crypto.keys()


def masked(email):
    local, domain = email.rsplit("@", 1)
    return local[:1] + "***@" + domain


def digest(operation, code, generation, key_id=None):
    return protected_digest([str(operation.id), str(operation.user_id), operation.purpose,
                             operation.email_destination, operation.target_email, generation, code], key_id)


def result(token, operation):
    at = crypto.now()
    return EmailChallengeResponse(challenge_token=token,
        masked_email=masked(operation.email_destination), generation=operation.code_generation,
        expires_in=max(0, int((crypto.utc(operation.code_expires_at) - at).total_seconds())),
        challenge_expires_in=max(0, int((crypto.utc(operation.expires_at) - at).total_seconds())),
        resend_after=max(0, settings.EMAIL_CODE_RESEND_SECONDS - int((at - crypto.utc(operation.sent_at)).total_seconds())))


async def send(session, user, operation):
    available()
    at = crypto.now()
    if crypto.utc(operation.expires_at) <= at:
        raise HTTPException(410, "Verification expired. Start again.")
    if operation.sent_at and (at - crypto.utc(operation.sent_at)).total_seconds() < settings.EMAIL_CODE_RESEND_SECONDS:
        raise HTTPException(429, "Wait before requesting another code.", headers={"Retry-After": str(settings.EMAIL_CODE_RESEND_SECONDS)})
    if operation.send_count >= settings.EMAIL_CODE_SEND_LIMIT:
        raise HTTPException(429, "Too many code requests. Start again later.")
    try:
        await quota(session, "email-send:" + str(user.id), settings.EMAIL_CODE_SEND_LIMIT)
    except HTTPException:
        await session.commit()
        raise
    operation.send_count += 1
    code = f"{secrets.randbelow(1_000_000):06d}"
    if operation.email_digest:
        old_key = operation.email_digest.split(":", 1)[0]
        while hmac.compare_digest(operation.email_digest, digest(operation, code, operation.code_generation, old_key)):
            code = f"{secrets.randbelow(1_000_000):06d}"
    generation = operation.code_generation + 1
    encoded = digest(operation, code, generation)
    # Keep the previous accepted code untouched if sending fails. Holding the
    # account lock serializes concurrent sends/verifications across workers.
    if not await send_verification_code(operation.email_destination, code, operation.purpose):
        await session.commit()
        raise HTTPException(503, "Could not send your code. Please try again later.")
    operation.email_digest = encoded
    operation.code_generation = generation
    operation.sent_at = at
    operation.code_expires_at = min(at + timedelta(seconds=settings.EMAIL_CODE_TTL_SECONDS), crypto.utc(operation.expires_at))


async def verify(session, user, operation, code):
    from src.app.two_factor import two_factor as flow
    await quota(session, "failure:" + str(user.id), settings.TWO_FACTOR_ACCOUNT_LIMIT, charge=False)
    if operation.code_expires_at and crypto.utc(operation.code_expires_at) <= crypto.now():
        raise HTTPException(408, "The code expired. Request another code.")
    if (not operation.email_digest or not operation.code_expires_at
            or (operation.purpose != "email_new" and operation.email_destination != user.email)):
        await flow.failed(session, user, operation)
    key_id = operation.email_digest.split(":", 1)[0]
    if not hmac.compare_digest(operation.email_digest, digest(operation, code, operation.code_generation, key_id)):
        await flow.failed(session, user, operation)
    operation.consumed_at = crypto.now()
    if operation.email_destination == user.email:
        user.is_verified = True


async def create(session, user, purpose, methods, *, browser=None, destination=None, target_email=None):
    from src.app.two_factor import two_factor as flow
    available()
    token, operation = await flow.create_operation(session, user, purpose, methods, browser=browser)
    operation.email_destination = destination or user.email
    operation.target_email = target_email
    operation.expires_at = crypto.now() + timedelta(seconds=settings.EMAIL_CHALLENGE_TTL_SECONDS)
    await send(session, user, operation)
    return token, operation
