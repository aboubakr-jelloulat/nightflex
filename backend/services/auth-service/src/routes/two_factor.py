import hmac
from fastapi import APIRouter, Depends, Request, Response, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession
from src.app import two_factor as flow, email_codes
from src.core.email import login_email_available
from src.core.security import decode_access_token, hash_token
from src.core.config import settings
from src.core.session_cookie import session_response
from src.core.database import get_db
from src.core.browser_security import allowed_origin
from src.core.rate_limit import source_limit
from src.core.two_factor_browser import verify_browser
from src.models.two_factor_operation import TwoFactorOperation
from src.models.user import User
from src.routes.profile import get_current_user
from src.schemas.auth import TokenResponse
from src.schemas.two_factor import (SensitiveRequest, StatusResponse, VerifyRequest, ChallengeTokenRequest,
    EmailChallengeResponse, SecurityChallengeRequest, EmailCodeConfirmation)


router = APIRouter(prefix="/api/v1/auth/2fa", tags=["two-factor authentication"], dependencies=[Depends(source_limit)])


@router.get("/status", response_model=StatusResponse)
async def status(user: User = Depends(get_current_user), session: AsyncSession = Depends(get_db)):
    return StatusResponse(enabled=user.is_2fa_enabled, enabled_at=user.two_factor_enabled_at,
        method=user.two_factor_method, masked_email=email_codes.masked(user.email),
        enrollment_available=settings.TWO_FACTOR_ENROLLMENT_ENABLED and login_email_available())


def check_origin(request):
    if not allowed_origin(request):
        raise HTTPException(403, "Invalid verification request.")


@router.post("/enable/start", response_model=EmailChallengeResponse)
async def enable_start(payload: SensitiveRequest, request: Request,
                       user: User = Depends(get_current_user), session: AsyncSession = Depends(get_db)):
    check_origin(request)
    claims = decode_access_token(request.headers["authorization"].split()[1])
    return await flow.start_email_enrollment(session, user, claims, payload)


@router.post("/enable/confirm", response_model=TokenResponse)
async def enable_confirm(payload: EmailCodeConfirmation, request: Request, response: Response,
                         user: User = Depends(get_current_user), session: AsyncSession = Depends(get_db)):
    check_origin(request)
    return session_response(response, await flow.confirm_email_enrollment(session, user, payload))


@router.post("/enable/cancel", status_code=204)
async def enable_cancel(payload: ChallengeTokenRequest, request: Request,
                        user: User = Depends(get_current_user), session: AsyncSession = Depends(get_db)):
    check_origin(request)
    await session.execute(delete(TwoFactorOperation).where(TwoFactorOperation.user_id == user.id,
        TwoFactorOperation.purpose == "enrollment", TwoFactorOperation.token_hash == hash_token(payload.challenge_token)))
    await session.commit()


@router.post("/security-challenge", response_model=EmailChallengeResponse)
async def security_challenge(payload: SecurityChallengeRequest, request: Request,
                             user: User = Depends(get_current_user), session: AsyncSession = Depends(get_db)):
    check_origin(request)
    if payload.purpose != "deletion":
        await flow.available(session, user)
    if user.two_factor_method != "email":
        raise HTTPException(409, "Email verification is not enabled.")
    if (payload.purpose == "email_change") != (payload.target_email is not None):
        raise HTTPException(400, "Provide the new address only for an email change.")
    token, operation = await email_codes.create(session, user, payload.purpose, ["session"],
        target_email=str(payload.target_email) if payload.target_email else None)
    await session.commit()
    return email_codes.result(token, operation)


@router.post("/security-challenge/resend", response_model=EmailChallengeResponse)
async def resend_security(payload: ChallengeTokenRequest, request: Request,
                          user: User = Depends(get_current_user), session: AsyncSession = Depends(get_db)):
    check_origin(request)
    candidate = await session.scalar(select(TwoFactorOperation).where(
        TwoFactorOperation.token_hash == hash_token(payload.challenge_token), TwoFactorOperation.user_id == user.id))
    if candidate is None or candidate.purpose not in {"deletion", "connection", "email_change", "email_new", "disable", "enrollment"}:
        raise HTTPException(410, "Verification is no longer valid. Start again.")
    _, operation = await flow.get_operation(session, payload.challenge_token, candidate.purpose, user)
    await email_codes.send(session, user, operation)
    await session.commit()
    return email_codes.result(payload.challenge_token, operation)


@router.post("/resend", response_model=EmailChallengeResponse)
async def resend_login(payload: ChallengeTokenRequest, request: Request, session: AsyncSession = Depends(get_db)):
    browser = verify_browser(request)
    user, operation = await flow.get_operation(session, payload.challenge_token, "login")
    if (user.two_factor_method != "email" or not operation.email_destination
            or not hmac.compare_digest(operation.browser_hash or "", hash_token(browser))):
        raise HTTPException(403, "Invalid sign-in request.")
    await email_codes.send(session, user, operation)
    await session.commit()
    return email_codes.result(payload.challenge_token, operation)


@router.post("/disable", response_model=TokenResponse)
async def disable(payload: SensitiveRequest, request: Request, response: Response,
                  user: User = Depends(get_current_user), session: AsyncSession = Depends(get_db)):
    check_origin(request)
    claims = decode_access_token(request.headers["authorization"].split()[1])
    return session_response(response, await flow.disable(session, user, claims, payload))


@router.post("/verify", response_model=TokenResponse)
async def verify(payload: VerifyRequest, request: Request, response: Response, session: AsyncSession = Depends(get_db)):
    tokens = await flow.finish_login(session, payload.challenge_token, payload, verify_browser(request))
    return session_response(response, tokens)


@router.post("/cancel", status_code=204)
async def cancel_login(payload: ChallengeTokenRequest, request: Request,
                       session: AsyncSession = Depends(get_db)):
    browser = verify_browser(request)
    candidate = await session.scalar(select(TwoFactorOperation).where(
        TwoFactorOperation.token_hash == hash_token(payload.challenge_token),
        TwoFactorOperation.purpose == "login"))
    if candidate is not None:
        if not hmac.compare_digest(candidate.browser_hash or "", hash_token(browser)):
            raise HTTPException(403, "Invalid sign-in request.")
        await flow.lock_user(session, candidate.user_id)
        await session.execute(delete(TwoFactorOperation).where(TwoFactorOperation.id == candidate.id))
        await session.commit()
