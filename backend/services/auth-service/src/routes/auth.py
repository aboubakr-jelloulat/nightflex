from uuid import UUID

import jwt
from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.auth import (
    authenticate,
    issue_token_pair,
    register,
    revoke_refresh_token,
    rotate_refresh_token,
)
from src.app.password_reset import create_password_reset_token, reset_password
from src.core.database import get_db
from src.core.security import decode_access_token
from src.models.user import User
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

bearer_scheme = HTTPBearer(auto_error=False)


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        409: {
            "model": ErrorResponse,
            "description": "email or username already taken",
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
            detail="email or username already taken",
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
            "description": "invalid or expired refresh token",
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
            detail="invalid or expired refresh token",
        )
    return tokens


@router.post(
    "/login",
    response_model=TokenResponse,
    responses={
        401: {
            "model": ErrorResponse,
            "description": "invalid credentials",
        },
    },
)
async def login_endpoint(
    payload: LoginRequest,
    session: AsyncSession = Depends(get_db),
) -> TokenResponse:
    user = await authenticate(session, payload)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid credentials",
        )
    return await issue_token_pair(session, user)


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
        detail="If that email is registered, a reset link has been sent."
    )


@router.post(
    "/reset-password",
    response_model=MessageResponse,
    responses={
        400: {
            "model": ErrorResponse,
            "description": "invalid or expired reset token",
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
            detail="invalid or expired reset token",
        )
    return MessageResponse(detail="Password updated. Please sign in.")


@router.post(
    "/validate",
    responses={
        401: {
            "model": ErrorResponse,
            "description": "invalid or expired access token",
        },
        404: {
            "model": ErrorResponse,
            "description": "user not found",
        },
    },
)
async def validate_token_endpoint(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    session: AsyncSession = Depends(get_db),
) -> Response:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="missing authorization header",
        )
    try:
        claims = decode_access_token(credentials.credentials)
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid or expired access token",
        )
    try:
        user_id = UUID(claims["sub"])
    except (KeyError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid token subject",
        )
    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="user not found",
        )
    return Response(
        status_code=status.HTTP_200_OK,
        headers={
            "X-User-Id": str(user.id),
            "X-Username": user.username,
            "X-Is-Verified": str(user.is_verified).lower(),
        },
    )