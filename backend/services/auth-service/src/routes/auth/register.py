from fastapi import APIRouter, Depends, Request, Response, HTTPException
from fastapi.responses import JSONResponse
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession
from src.app.auth import register as registration, signup_codes
from src.core.auth import session_cookie
from src.core.infra.database import get_db
from src.app.two_factor.email_codes import resend_seconds
from src.core.shared.tokens import hash_token
from src.models.auth.pending_registration import PendingRegistration
from src.core.shared.rate_limit import source_limit
from src.schemas.auth.auth import RegisterRequest, TokenResponse
from src.schemas.auth.register import RegistrationCode, RegistrationSession

router = APIRouter(prefix="/api/v1/auth/register", tags=["registration"], dependencies=[Depends(source_limit)])


@router.post("", response_model=RegistrationSession, status_code=202)
async def start(
    payload: RegisterRequest, request: Request, response: Response, session: AsyncSession = Depends(get_db)
):
    session_cookie.check_origin(request)
    attempt, value = await registration.start(session, payload, request)
    registration.cookie(response, value)
    return registration.result(attempt, value)


@router.get("/session", response_model=RegistrationSession)
async def status(request: Request, session: AsyncSession = Depends(get_db)):
    try:
        return registration.result(await registration.pending(session, request), registration.browser(request))
    except HTTPException as exc:
        if exc.status_code not in (404, 410):
            raise
        response = JSONResponse(status_code=exc.status_code, content={"detail": exc.detail}, headers=exc.headers)
        registration.clear_cookie(response)
        return response


@router.post("/verify", response_model=TokenResponse, status_code=201)
async def verify(
    payload: RegistrationCode, request: Request, response: Response, session: AsyncSession = Depends(get_db)
):
    tokens = await registration.verify(session, request, payload.code)
    registration.clear_cookie(response)
    return session_cookie.session_response(response, tokens)


@router.post("/resend", response_model=RegistrationSession)
async def resend(request: Request, session: AsyncSession = Depends(get_db)):
    attempt = await registration.pending(session, request, lock=True)
    delivered = await signup_codes.send(session, attempt)
    await session.commit()
    if not delivered:
        raise HTTPException(
            503,
            "Could not send your registration code. Please try again later.",
            headers={"Retry-After": str(resend_seconds())},
        )
    return registration.result(attempt, registration.browser(request))


@router.post("/cancel", status_code=204)
async def cancel(request: Request, response: Response, session: AsyncSession = Depends(get_db)):
    session_cookie.check_origin(request)
    if request.cookies.get(registration.COOKIE):
        value = registration.browser(request, csrf=True)
        await session.execute(delete(PendingRegistration).where(PendingRegistration.browser_hash == hash_token(value)))
        await session.commit()
    registration.clear_cookie(response)
