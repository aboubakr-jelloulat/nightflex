from fastapi import APIRouter, Depends, HTTPException, status, Request, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.auth import (
    authenticate,
    register,
    revoke_refresh_token,
    rotate_refresh_token,
)
from src.app.password_reset import create_password_reset_token, reset_password
from src.core.database import get_db
from src.models.user import User
from src.app import two_factor
from src.schemas.two_factor import ChallengeResponse
from src.routes.two_factor import source_limit
from src.schemas.auth import (
    ErrorResponse,
    ForgotPasswordRequest,
    LoginRequest,
    LogoutRequest,
    MessageResponse,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
)

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        409: {
            "model": ErrorResponse,
            "description": "email or username already exists",
        },
    },
)
async def register_endpoint(
    payload: RegisterRequest,
    session: AsyncSession = Depends(get_db),
) -> TokenResponse:
    result = await session.execute(
        select(User).where(
            (User.email == str(payload.email)) | (User.username == payload.username)
        )
    )
    if result.scalar_one_or_none() is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="email or username already exists",
        )
    return await register(session, payload)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        401: {
            "model": ErrorResponse,
            "description": "invalid or expired refresh token",
        },
    },
)
async def logout_endpoint(
    payload: LogoutRequest,
    session: AsyncSession = Depends(get_db),
) -> None:
    if not await revoke_refresh_token(session, payload.refresh_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid or expired refresh token",
        )


@router.post(
    "/refresh",
    response_model=TokenResponse,
    responses={
        401: {
            "model": ErrorResponse,
            "description": "Please sign in again.",
        },
    },
)
async def refresh_endpoint(
    payload: RefreshRequest,
    session: AsyncSession = Depends(get_db),
) -> TokenResponse:
    tokens = await rotate_refresh_token(session, payload.refresh_token)
    if tokens is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Please sign in again.",
        )
    return tokens


@router.post(
    "/login",
    response_model=TokenResponse | ChallengeResponse,
    dependencies=[Depends(source_limit)],
    responses={
        401: {
            "model": ErrorResponse,
            "description": "Invalid username or password!",
        },
    },
)
async def login_endpoint(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_db),
) -> TokenResponse | ChallengeResponse:
    await two_factor.quota(session, "password-login:" + payload.username, 20)
    await session.commit()
    user = await authenticate(session, payload)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password!",
        )
    result = await two_factor.complete_primary(session, user, ["pwd"], request, response)
    await two_factor.commit(session)
    return result


@router.post(
    "/forgot-password",
    response_model=MessageResponse,
)
async def forgot_password_endpoint(
    payload: ForgotPasswordRequest,
    session: AsyncSession = Depends(get_db),
) -> MessageResponse:
    await create_password_reset_token(session, str(payload.email))
    return MessageResponse(
        detail="a reset link has been sent to your email"
    )


@router.post(
    "/reset-password",
    response_model=MessageResponse,
    responses={
        400: {
            "model": ErrorResponse,
            "description": "invalid or expired reset link",
        },
    },
)
async def reset_password_endpoint(
    payload: ResetPasswordRequest,
    session: AsyncSession = Depends(get_db),
) -> MessageResponse:
    if not await reset_password(session, payload.token, payload.password):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="invalid or expired reset link",
        )
    return MessageResponse(detail="Password updated. Please sign in.")
