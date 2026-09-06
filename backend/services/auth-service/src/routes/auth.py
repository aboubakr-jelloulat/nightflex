from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.auth import (
    authenticate,
    issue_token_pair,
    register,
    revoke_refresh_token,
    rotate_refresh_token,
)
from src.core.database import get_db
from src.models.user import User
from src.schemas.auth import (
    ErrorResponse,
    LoginRequest,
    LogoutRequest,
    RegisterRequest,
    RefreshRequest,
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