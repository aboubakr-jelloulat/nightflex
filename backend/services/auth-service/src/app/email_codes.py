"""Purpose-bound email codes. Callers hold the account and operation locks."""
import base64
import hashlib
import hmac
import json
import secrets
from datetime import timedelta

from fastapi import HTTPException

from src.core import two_factor as crypto
from src.core.config import settings
from src.core.email import login_email_available, send_login_code
from src.schemas.two_factor import EmailChallengeResponse


def available():
    if not login_email_available():
        raise HTTPException(503, "Email verification is unavailable. Please try again later.")
    crypto.keys()


def masked(email):
    local, domain = email.rsplit("@", 1)
    return local[:1] + "***@" + domain


def digest(operation, code, generation, key_id=None):
    crypto.keys()  # Validate the dedicated key ring; retain old keys until codes expire.
    key_id = key_id or settings.TWO_FACTOR_ACTIVE_KEY
    try:
        raw = base64.urlsafe_b64decode(json.loads(settings.TWO_FACTOR_KEYS)[key_id])
    except (ValueError, KeyError, TypeError):
        raise HTTPException(503, "Email verification is temporarily unavailable.") from None
    key = hmac.digest(raw, b"nightflex/email-code/v1", "sha256")
    message = json.dumps([str(operation.id), str(operation.user_id), operation.purpose,
                          operation.email_destination, operation.target_email, generation, code], separators=(",", ":"))
    return key_id + ":" + hmac.new(key, message.encode(), hashlib.sha256).hexdigest()


def result(token, operation):
    at = crypto.now()
    return EmailChallengeResponse(challenge_token=token,
        masked_email=masked(operation.email_destination), generation=operation.code_generation,
        expires_in=max(0, int((crypto.utc(operation.code_expires_at) - at).total_seconds())),
        challenge_expires_in=max(0, int((crypto.utc(operation.expires_at) - at).total_seconds())),
        resend_after=max(0, settings.EMAIL_CODE_RESEND_SECONDS - int((at - crypto.utc(operation.sent_at)).total_seconds())))


async def send(session, user, operation):
    from src.app import two_factor as flow
    available()
    at = crypto.now()
    if crypto.utc(operation.expires_at) <= at:
        raise HTTPException(400, "Verification expired. Start again.")
    if operation.sent_at and (at - crypto.utc(operation.sent_at)).total_seconds() < settings.EMAIL_CODE_RESEND_SECONDS:
        raise HTTPException(429, "Wait before requesting another code.", headers={"Retry-After": str(settings.EMAIL_CODE_RESEND_SECONDS)})
    if operation.send_count >= settings.EMAIL_CODE_SEND_LIMIT:
        raise HTTPException(429, "Too many code requests. Start again later.")
    try:
        await flow.quota(session, "email-send:" + str(user.id), settings.EMAIL_CODE_SEND_LIMIT)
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
    if not await send_login_code(operation.email_destination, code, operation.purpose):
        await session.commit()
        raise HTTPException(503, "Could not send your code. Please try again later.")
    operation.email_digest = encoded
    operation.code_generation = generation
    operation.sent_at = at
    operation.code_expires_at = min(at + timedelta(seconds=settings.EMAIL_CODE_TTL_SECONDS), crypto.utc(operation.expires_at))


async def verify(session, user, operation, code):
    from src.app import two_factor as flow
    await flow.quota(session, "failure:" + str(user.id), settings.TWO_FACTOR_ACCOUNT_LIMIT, charge=False)
    if (not operation.email_digest or not operation.code_expires_at
            or crypto.utc(operation.code_expires_at) <= crypto.now()
            or (operation.purpose != "email_new" and operation.email_destination != user.email)):
        await flow.failed(session, user, operation)
    key_id = operation.email_digest.split(":", 1)[0]
    if not hmac.compare_digest(operation.email_digest, digest(operation, code, operation.code_generation, key_id)):
        await flow.failed(session, user, operation)
    operation.consumed_at = crypto.now()
    if operation.email_destination == user.email:
        user.is_verified = True


async def create(session, user, purpose, methods, *, browser=None, destination=None, target_email=None):
    from src.app import two_factor as flow
    available()
    token, operation = await flow.create_operation(session, user, purpose, methods, browser=browser)
    operation.email_destination = destination or user.email
    operation.target_email = target_email
    operation.expires_at = crypto.now() + timedelta(seconds=settings.EMAIL_CHALLENGE_TTL_SECONDS)
    await send(session, user, operation)
    return token, operation
