import hmac
import secrets
from datetime import timedelta
from math import ceil
from fastapi import HTTPException
from sqlalchemy import update
from src.models.auth.pending_registration import PendingRegistration
from src.app.two_factor import email_codes
from src.core.config import settings
from src.core.email_code_digest import digest
from src.core.shared.rate_limit import quota
from src.core.shared.clock import now, utc


def code_digest(attempt, code, generation, key_id=None):
    return digest(["registration", str(attempt.id), attempt.email, generation, code], key_id)


async def send(session, attempt) -> bool:
    email_codes.available()
    at = now()
    if attempt.sent_at and (at - utc(attempt.sent_at)).total_seconds() < email_codes.resend_seconds():
        raise HTTPException(
            429,
            "Wait before requesting another code.",
            headers={
                "Retry-After": str(max(1, ceil(
                    email_codes.resend_seconds() - (at - utc(attempt.sent_at)).total_seconds()
                )))
            },
        )
    if attempt.send_count >= settings.EMAIL_CODE_SEND_LIMIT:
        raise HTTPException(429, "Too many code requests. Cancel registration and try again later.")
    await quota(session, "registration-send:" + attempt.email.lower(), settings.EMAIL_CODE_SEND_LIMIT)
    attempt.send_count += 1
    attempt.sent_at = at
    code = f"{secrets.randbelow(1_000_000):06d}"
    if attempt.code_digest:
        key_id = attempt.code_digest.split(":", 1)[0]
        while hmac.compare_digest(attempt.code_digest, code_digest(attempt, code, attempt.generation, key_id)):
            code = f"{secrets.randbelow(1_000_000):06d}"
    generation = attempt.generation + 1
    encoded = code_digest(attempt, code, generation)
    previous = dict(code_digest=attempt.code_digest, generation=attempt.generation,
                    code_expires_at=attempt.code_expires_at)
    attempt.code_digest = encoded
    attempt.generation = generation
    attempt.code_expires_at = min(at + timedelta(seconds=settings.EMAIL_CODE_TTL_SECONDS), utc(attempt.expires_at))
    attempt_id, send_count, destination = attempt.id, attempt.send_count, attempt.email
    await session.commit()
    if not await email_codes.send_verification_code(destination, code, "registration"):
        await session.execute(update(PendingRegistration).where(
            PendingRegistration.id == attempt_id,
            PendingRegistration.generation == generation,
            PendingRegistration.send_count == send_count,
        ).values(**previous).execution_options(synchronize_session=False))
        await session.commit()
        return False
    return True


async def verify(session, attempt, code):
    if attempt.attempts >= settings.TWO_FACTOR_MAX_ATTEMPTS:
        raise HTTPException(429, "Too many incorrect codes. Cancel registration and try again later.")
    failure_key = "registration-failure:" + attempt.email.lower()
    await quota(session, failure_key, settings.TWO_FACTOR_ACCOUNT_LIMIT, charge=False)
    if not attempt.code_digest or not attempt.code_expires_at or utc(attempt.code_expires_at) <= now():
        raise HTTPException(400, "Code expired. Request a new code.")
    key_id = attempt.code_digest.split(":", 1)[0]
    if not hmac.compare_digest(attempt.code_digest, code_digest(attempt, code, attempt.generation, key_id)):
        attempt.attempts += 1
        await quota(session, failure_key, settings.TWO_FACTOR_ACCOUNT_LIMIT)
        await session.commit()
        raise HTTPException(400, "Incorrect verification code.")


def details(attempt):
    at = now()
    return dict(
        masked_email=email_codes.masked(attempt.email),
        generation=attempt.generation,
        expires_in=(max(0, int((utc(attempt.code_expires_at) - at).total_seconds())) if attempt.code_expires_at else 0),
        challenge_expires_in=max(0, int((utc(attempt.expires_at) - at).total_seconds())),
        resend_after=(
            max(0, email_codes.resend_seconds() - int((at - utc(attempt.sent_at)).total_seconds()))
            if attempt.sent_at
            else 0
        ),
    )
