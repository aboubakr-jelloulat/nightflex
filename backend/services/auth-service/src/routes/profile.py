from src.app.deletion_state import has_active_deletion
from src.models.oauth_link import OAuthLink
from datetime import datetime, timezone
from uuid import UUID

import jwt
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.avatar import MAX_AVATAR_BYTES, avatar_url, process_avatar
from src.core.database import get_db
from src.core.security import (
    decode_access_token,
    current_authentication,
    verify_avatar_signature,
)
from src.models.user import User
from src.schemas.auth import ErrorResponse, UserResponse
from src.schemas.profile import ProfileUpdateRequest
from src.app import two_factor
from src.core.config import settings
from src.app import email_codes
from src.schemas.two_factor import EmailChangeRequest, EmailChangeConfirm, EmailChallengeResponse
from src.core.two_factor_browser import allowed_origin
from sqlalchemy.exc import IntegrityError

router = APIRouter(prefix="/api/v1/profile", tags=["profile"])

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    session: AsyncSession = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        payload = decode_access_token(credentials.credentials)
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid or expired access token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    try:
        user_id = UUID(payload["sub"])
    except (KeyError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid token subject",
        )
    query = select(User).where(User.id == user_id)
    if request.method not in {"GET", "HEAD"}:
        query = query.with_for_update().execution_options(populate_existing=True)
    result = await session.execute(query)
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid or expired access token",
        )
    if request.method not in {"GET", "HEAD"} and not request.url.path.startswith(("/api/v1/profile/deletion", "/api/v1/auth/google/connection/")):
        if await has_active_deletion(session, user.id):
            raise HTTPException(403, "Account deletion is in progress. Retry cleanup from your profile.")
    if not current_authentication(user, payload):
        raise HTTPException(401, "Please sign in again.")
    return user


def to_user_response(user: User) -> UserResponse:
    data = UserResponse.model_validate(user)
    data.avatar_url = avatar_url(user.id, user.has_avatar)
    return data


@router.get(
    "",
    response_model=UserResponse,
    responses={
        401: {
            "model": ErrorResponse,
            "description": "not authenticated / invalid token",
        },
    },
)
async def get_profile(
    current_user: User = Depends(get_current_user),
) -> UserResponse:
    return to_user_response(current_user)


@router.put(
    "",
    response_model=UserResponse,
    responses={
        400: {
            "model": ErrorResponse,
            "description": "current password required or incorrect",
        },
        401: {
            "model": ErrorResponse,
            "description": "not authenticated / invalid token",
        },
        409: {
            "model": ErrorResponse,
            "description": "email or username already taken",
        },
    },
)
async def update_profile(
    payload: ProfileUpdateRequest,
    request: Request,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> UserResponse:
    updates = payload.model_dump(exclude_unset=True)

    new_email = updates.pop("email", None)
    updates.pop("password", None)
    updates.pop("second_factor", None)
    email_changed = new_email is not None and str(new_email) != current_user.email
    if email_changed:
        raise HTTPException(400, "Use the email verification flow to change your email address.")
    new_username = updates.pop("username", None)
    if new_username is not None and new_username != current_user.username:
        result = await session.execute(
            select(User).where(User.username == new_username)
        )
        if result.scalar_one_or_none() is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="username is already in use",
            )
        current_user.username = new_username

    for field, value in updates.items():
        setattr(current_user, field, value)
    session.add(current_user)
    await two_factor.commit(session)
    await session.refresh(current_user)
    return to_user_response(current_user)


@router.post("/email-change/start", response_model=EmailChallengeResponse)
async def start_email_change(payload: EmailChangeRequest, request: Request,
                            session: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    if not allowed_origin(request):
        raise HTTPException(403, "Invalid email change request.")
    await two_factor.quota(session, "source:" + (request.client.host if request.client else "unknown"), settings.TWO_FACTOR_SOURCE_LIMIT)
    if user.password_hash is None or await session.scalar(select(OAuthLink.id).where(
            OAuthLink.user_id == user.id, OAuthLink.provider == "google")):
        raise HTTPException(400, "Email changes are not available for accounts that sign in with Google.")
    destination = str(payload.email)
    if destination == user.email:
        raise HTTPException(409, "This is already your account email.")
    if await session.scalar(select(User.id).where(User.email == destination)):
        raise HTTPException(409, "Email is already in use.")
    methods = await two_factor.verify_sensitive(session, user, payload.password, payload.second_factor,
                                               purpose="email_change", target_email=destination)
    token, operation = await email_codes.create(session, user, "email_new", methods, destination=destination)
    await two_factor.commit(session)
    return email_codes.result(token, operation)


@router.post("/email-change/confirm", response_model=UserResponse)
async def confirm_email_change(payload: EmailChangeConfirm, request: Request,
                              session: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    if not allowed_origin(request):
        raise HTTPException(403, "Invalid email change request.")
    await two_factor.quota(session, "source:" + (request.client.host if request.client else "unknown"), settings.TWO_FACTOR_SOURCE_LIMIT)
    _, operation = await two_factor.get_operation(session, payload.challenge_token, "email_new", user)
    destination = operation.email_destination
    if await session.scalar(select(User.id).where(User.email == destination, User.id != user.id)):
        raise HTTPException(409, "Email is already in use.")
    await email_codes.verify(session, user, operation, payload.code)
    two_factor.event(session, user, "email_changed")  # Notify the previous address.
    user.email = destination
    user.is_verified = True
    two_factor.event(session, user, "email_changed")  # Notify the new address too.
    try:
        await two_factor.invalidate(session, user)
        await two_factor.commit(session)
    except IntegrityError:
        await session.rollback()
        raise HTTPException(409, "Email is already in use.") from None
    await session.refresh(user)
    return to_user_response(user)


@router.post(
    "/avatar",
    response_model=UserResponse,
    responses={
        400: {
            "model": ErrorResponse,
            "description": "invalid avatar image",
        },
        401: {
            "model": ErrorResponse,
            "description": "not authenticated / invalid token",
        },
    },
)
async def upload_avatar(
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    file: UploadFile = File(...),
) -> UserResponse:
    data = await file.read(MAX_AVATAR_BYTES + 1)
    try:
        processed = process_avatar(data, file.content_type or "")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    current_user.avatar_data = processed
    current_user.avatar_content_type = "image/webp"
    session.add(current_user)
    await session.commit()
    await session.refresh(current_user)
    return to_user_response(current_user)


@router.get(
    "/avatar/{user_id}",
    responses={
        403: {"description": "invalid or expired signature"},
        404: {"description": "avatar not found"},
    },
)
async def get_avatar(
    user_id: UUID,
    session: AsyncSession = Depends(get_db),
    sig: str = "",
    exp: int = 0,
) -> Response:
    if not sig or not exp or not verify_avatar_signature(str(user_id), exp, sig):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="invalid or expired signature",
        )
    if exp < int(datetime.now(timezone.utc).timestamp()):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="invalid or expired signature",
        )
    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None or user.avatar_data is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="avatar not found",
        )
    return Response(
        content=user.avatar_data,
        media_type=user.avatar_content_type or "image/webp",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@router.delete(
    "/avatar",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        401: {
            "model": ErrorResponse,
            "description": "not authenticated / invalid token",
        },
    },
)
async def delete_avatar(
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> None:
    current_user.avatar_data = None
    current_user.avatar_content_type = None
    session.add(current_user)
    await session.commit()
