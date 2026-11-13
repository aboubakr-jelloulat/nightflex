from src.core.shared.rate_limit import quota
from fastapi import APIRouter, Depends, HTTPException, status, Request, Response
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.auth.auth import IssuedSession, authenticate, revoke_refresh_token, rotate_refresh_token
from src.app.auth.password_reset import (
    create_password_reset_token,
    reset_password,
    validate_reset_token,
    RESET_RESEND_SECONDS,
    RESET_SUBMISSION_LIMIT,
    RESET_WINDOW_SECONDS,
)
from src.core.infra.database import get_db
from src.core.auth import session_cookie
from src.core.auth.access_tokens import create_stream_token
from src.routes.auth.internal import validate_access_token
from src.app.two_factor import two_factor
from src.schemas.two_factor import ChallengeResponse
from src.core.shared.rate_limit import source_limit
from src.schemas.auth.auth import (
    ErrorResponse,
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LoginRequest,
    MessageResponse,
    ResetPasswordRequest,
    ResetTokenRequest,
    TokenResponse,
)

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
bearer_scheme = HTTPBearer(auto_error=False)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout_endpoint(request: Request, response: Response, session: AsyncSession = Depends(get_db)) -> None:
    session_cookie.check_cookie_request(request)
    token = request.cookies.get(session_cookie.COOKIE)
    if token:
        await revoke_refresh_token(session, token)
    session_cookie.clear_cookie(response)


@router.post(
    "/refresh",
    response_model=TokenResponse,
    responses={401: {"model": ErrorResponse, "description": "Please sign in again."}},
)
async def refresh_endpoint(
    request: Request, response: Response, session: AsyncSession = Depends(get_db)
) -> TokenResponse | Response:
    session_cookie.check_cookie_request(request)
    token = request.cookies.get(session_cookie.COOKIE)
    tokens = await rotate_refresh_token(session, token) if token else None
    if tokens is None:
        failure = JSONResponse(status_code=401, content={"detail": "Please sign in again."})
        session_cookie.clear_cookie(failure)
        return failure
    return session_cookie.session_response(response, tokens, preserve_stream=True)


@router.post("/stream-session", status_code=status.HTTP_204_NO_CONTENT)
async def stream_session_endpoint(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    session: AsyncSession = Depends(get_db),
) -> Response:
    session_cookie.check_origin(request)
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="missing authorization header")
    _, claims = await validate_access_token(session, credentials.credentials)
    response = Response(status_code=status.HTTP_204_NO_CONTENT)
    session_cookie.set_stream_cookie(response, create_stream_token(claims))
    return response


@router.post(
    "/login",
    response_model=TokenResponse | ChallengeResponse,
    dependencies=[Depends(source_limit)],
    responses={401: {"model": ErrorResponse, "description": "Invalid email, username, or password."}},
)
async def login_endpoint(
    payload: LoginRequest, request: Request, response: Response, session: AsyncSession = Depends(get_db)
) -> TokenResponse | ChallengeResponse:
    session_cookie.check_origin(request)
    await quota(session, "password-login:" + payload.identifier, 20)
    await session.commit()
    user = await authenticate(session, payload)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email, username, or password.")
    result = await two_factor.complete_primary(session, user, ["pwd"], request, response)
    await two_factor.commit(session)
    return session_cookie.session_response(response, result) if isinstance(result, IssuedSession) else result


@router.post("/forgot-password", response_model=ForgotPasswordResponse, dependencies=[Depends(source_limit)])
async def forgot_password_endpoint(
    payload: ForgotPasswordRequest, request: Request, response: Response, session: AsyncSession = Depends(get_db)
) -> ForgotPasswordResponse:
    session_cookie.check_origin(request)
    await create_password_reset_token(session, str(payload.email))
    response.headers["Retry-After"] = str(RESET_RESEND_SECONDS)
    return ForgotPasswordResponse(detail="a reset link has been sent to your email", resend_after=RESET_RESEND_SECONDS)


@router.post(
    "/reset-password/validate",
    response_model=MessageResponse,
    dependencies=[Depends(source_limit)],
)
async def validate_reset_token_endpoint(
    payload: ResetTokenRequest, request: Request, response: Response, session: AsyncSession = Depends(get_db)
) -> MessageResponse:
    session_cookie.check_origin(request)
    response.headers["Cache-Control"] = "no-store"
    address = request.client.host if request.client else "unknown"
    await quota(session, "reset-validate:" + address, RESET_SUBMISSION_LIMIT, window_seconds=RESET_WINDOW_SECONDS)
    await session.commit()
    if not await validate_reset_token(session, payload.token):
        raise HTTPException(400, "invalid or expired reset link", headers={"Cache-Control": "no-store"})
    return MessageResponse(detail="Reset link is valid.")


@router.post(
    "/reset-password",
    response_model=MessageResponse,
    dependencies=[Depends(source_limit)],
    responses={400: {"model": ErrorResponse, "description": "invalid or expired reset link"}},
)
async def reset_password_endpoint(
    payload: ResetPasswordRequest, request: Request, session: AsyncSession = Depends(get_db)
) -> MessageResponse:
    session_cookie.check_origin(request)
    address = request.client.host if request.client else "unknown"
    await quota(session, "reset-submit:" + address, RESET_SUBMISSION_LIMIT, window_seconds=RESET_WINDOW_SECONDS)
    await session.commit()
    if not await reset_password(session, payload.token, payload.password):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="invalid or expired reset link")
    return MessageResponse(detail="Password updated. Please sign in.")
