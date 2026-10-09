import hmac
from fastapi import APIRouter, Depends, Request, Response, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from src.app import two_factor as flow, email_codes
from src.core.email import login_email_available
from src.core.security import decode_access_token, hash_token
from src.core.config import settings
from src.core.database import get_db
from src.core.two_factor_browser import clear_browser, verify_browser, allowed_origin
from src.models.two_factor_operation import TwoFactorOperation
from src.models.user import User
from src.routes.profile import get_current_user
from src.schemas.auth import TokenResponse
from src.schemas.two_factor import (ConfirmRequest, ManagementResponse, OperationRequest,
    SensitiveRequest, DisableRequest, SetupResponse, StatusResponse, VerifyRequest, ChallengeTokenRequest,
    EmailChallengeResponse, SecurityChallengeRequest)


async def source_limit(request: Request, session: AsyncSession = Depends(get_db)):
    # Do not parse arbitrary forwarded headers; proxy trust belongs to the ASGI server.
    address = request.client.host if request.client else "unknown"
    await flow.quota(session, "source:" + address, settings.TWO_FACTOR_SOURCE_LIMIT)
    # Runs before account dependencies: persist malformed and unsuccessful requests too.
    await session.commit()


router = APIRouter(prefix="/api/v1/auth/2fa", tags=["two-factor authentication"], dependencies=[Depends(source_limit)])


@router.get("/status", response_model=StatusResponse)
async def status(user: User = Depends(get_current_user), session: AsyncSession = Depends(get_db)):
    return StatusResponse(enabled=user.is_2fa_enabled, enabled_at=user.two_factor_enabled_at,
        method=user.two_factor_method, masked_email=email_codes.masked(user.email),
        enrollment_available=settings.TWO_FACTOR_ENROLLMENT_ENABLED and login_email_available())


def check_origin(request):
    if not allowed_origin(request):
        raise HTTPException(403, "Invalid verification request.")


@router.post("/enable", response_model=ManagementResponse)
async def enable(request: Request, payload: SensitiveRequest | None = None,
                 user: User = Depends(get_current_user), session: AsyncSession = Depends(get_db)):
    check_origin(request)
    claims = decode_access_token(request.headers["authorization"].split()[1])
    return await flow.enable_email(session, user, claims, payload)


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
    if candidate is None or candidate.purpose not in {"deletion", "connection", "email_change", "email_new"}:
        raise HTTPException(400, "Invalid or expired verification.")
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


def setup_routes(path, purpose):
    @router.post(path, response_model=SetupResponse, name=purpose + "_start")
    async def start(payload: SensitiveRequest, user: User = Depends(get_current_user), session: AsyncSession = Depends(get_db)):
        return await flow.start_setup(session, user, payload, purpose)

    @router.post(path + "/confirm", response_model=ManagementResponse, name=purpose + "_confirm")
    async def confirm(payload: ConfirmRequest, user: User = Depends(get_current_user), session: AsyncSession = Depends(get_db)):
        return await flow.confirm_setup(session, user, payload, purpose)

    @router.post(path + "/cancel", status_code=204, name=purpose + "_cancel")
    async def cancel(payload: OperationRequest, user: User = Depends(get_current_user), session: AsyncSession = Depends(get_db)):
        await flow.cancel_setup(session, user, payload, purpose)


setup_routes("/setup", "enrollment")
setup_routes("/replacement", "replacement")


@router.post("/recovery-codes/regenerate", status_code=410)
async def regenerate(payload: SensitiveRequest, user: User = Depends(get_current_user), session: AsyncSession = Depends(get_db)):
    raise HTTPException(410, "Recovery codes have been retired. Use your email or existing authenticator to verify your account.")


@router.post("/disable", response_model=ManagementResponse)
async def disable(request: Request, payload: DisableRequest | None = None,
                  user: User = Depends(get_current_user), session: AsyncSession = Depends(get_db)):
    check_origin(request)
    claims = decode_access_token(request.headers["authorization"].split()[1])
    return await flow.disable(session, user, claims)


@router.post("/verify", response_model=TokenResponse)
async def verify(payload: VerifyRequest, request: Request, response: Response, session: AsyncSession = Depends(get_db)):
    tokens = await flow.finish_login(session, payload.challenge_token, payload, verify_browser(request))
    clear_browser(response)
    return tokens
