from src.app.auth.auth import active_authentication
from src.core.shared.rate_limit import quota, source_limit
from src.app.profile.deletion_state import has_active_deletion
from src.models.oauth.oauth_link import OAuthLink
from datetime import datetime, timezone
from uuid import UUID

import jwt
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select, delete, func
from sqlalchemy.ext.asyncio import AsyncSession

from src.app.profile.avatar import MAX_AVATAR_BYTES, avatar_url, process_avatar_async
from src.core.infra.database import get_db
from src.core.auth.access_tokens import decode_access_token
from src.core.profile.avatar_signing import verify_avatar_signature
from src.core.shared.tokens import hash_token
from src.models.profile.user import User
from src.schemas.auth.auth import ErrorResponse
from src.schemas.profile.profile import ProfileUpdateRequest, ProfileResponse
from src.app.two_factor import two_factor
from src.app.two_factor import email_codes
from src.schemas.two_factor.two_factor import EmailChangeRequest, EmailCodeConfirmation, EmailChallengeResponse, ChallengeTokenRequest
from src.models.two_factor.two_factor_operation import TwoFactorOperation
from src.core.browser.browser_security import allowed_origin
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
    if await has_active_deletion(session, user.id):
        cleanup_reads = {"/api/v1/profile", "/api/v1/profile/deletion", "/api/v1/auth/2fa/status"}
        cleanup_writes = {"/api/v1/profile/deletion/start", "/api/v1/profile/deletion/finish",
                          "/api/v1/profile/deletion/cancel", "/api/v1/auth/2fa/security-challenge",
                          "/api/v1/auth/2fa/security-challenge/resend"}
        allowed = request.url.path in (cleanup_reads if request.method in {"GET", "HEAD"} else cleanup_writes)
        if not allowed:
            raise HTTPException(403, "Account deletion is in progress. Retry cleanup from your profile.")
        # The security-challenge handlers additionally enforce deletion purpose.
    if not await active_authentication(session, user, payload):
        raise HTTPException(401, "Please sign in again.")
    return user


async def email_change_unavailable_reason(session, user):
    if user.password_hash is None:
        return "Set a Nightflex password before changing your email."
    if await session.scalar(select(OAuthLink.id).where(
            OAuthLink.user_id == user.id, OAuthLink.provider == "google")):
        return "Email changes are not available for accounts that sign in with Google."
    return None


async def require_email_change(session, user):
    reason = await email_change_unavailable_reason(session, user)
    if reason:
        raise HTTPException(409, reason)


async def to_user_response(session, user: User) -> ProfileResponse:
    data = ProfileResponse.model_validate(user)
    data.avatar_url = avatar_url(user.id, user.has_avatar)
    data.email_change_unavailable_reason = await email_change_unavailable_reason(session, user)
    return data


def unique_conflict(exc, names):
    # asyncpg exposes the PostgreSQL constraint on the adapted exception's cause.
    cause = exc.orig.__cause__ or exc.orig
    return (getattr(cause, "sqlstate", None) == "23505"
            and getattr(cause, "constraint_name", None) in names)


@router.get(
    "",
    response_model=ProfileResponse,
    responses={
        401: {
            "model": ErrorResponse,
            "description": "not authenticated / invalid token",
        },
    },
)
async def get_profile(
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProfileResponse:
    return await to_user_response(session, current_user)


@router.put(
    "",
    response_model=ProfileResponse,
    responses={
        422: {
            "model": ErrorResponse,
            "description": "invalid profile fields",
        },
        401: {
            "model": ErrorResponse,
            "description": "not authenticated / invalid token",
        },
        409: {
            "model": ErrorResponse,
            "description": "username already taken",
        },
    },
)
async def update_profile(
    payload: ProfileUpdateRequest,
    request: Request,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ProfileResponse:
    updates = payload.model_dump(exclude_unset=True)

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
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        if unique_conflict(exc, {"ix_users_username"}):
            raise HTTPException(409, "username is already in use") from None
        raise
    await session.refresh(current_user)
    return await to_user_response(session, current_user)


@router.post("/email-change/start", response_model=EmailChallengeResponse, dependencies=[Depends(source_limit)])
async def start_email_change(payload: EmailChangeRequest, request: Request,
                            session: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    if not allowed_origin(request):
        raise HTTPException(403, "Invalid email change request.")
    await require_email_change(session, user)
    destination = str(payload.email).lower()
    if destination == user.email.lower():
        raise HTTPException(409, "This is already your account email.")
    if await session.scalar(select(User.id).where(func.lower(User.email) == destination)):
        raise HTTPException(409, "Email is already in use.")
    methods = await two_factor.verify_sensitive(session, user, payload.password, payload.second_factor,
                                               purpose="email_change", target_email=destination)
    token, operation = await email_codes.create(session, user, "email_new", methods, destination=destination)
    await two_factor.commit(session)
    return email_codes.result(token, operation)


@router.post("/email-change/confirm", response_model=ProfileResponse, dependencies=[Depends(source_limit)])
async def confirm_email_change(payload: EmailCodeConfirmation, request: Request,
                              session: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    if not allowed_origin(request):
        raise HTTPException(403, "Invalid email change request.")
    _, operation = await two_factor.get_operation(session, payload.challenge_token, "email_new", user)
    await require_email_change(session, user)
    destination = operation.email_destination.lower()
    if await session.scalar(select(User.id).where(func.lower(User.email) == destination, User.id != user.id)):
        raise HTTPException(409, "Email is already in use.")
    await email_codes.verify(session, user, operation, payload.code)
    two_factor.event(session, user, "email_changed")  # Notify the previous address.
    user.email = destination
    user.is_verified = True
    two_factor.event(session, user, "email_changed")  # Notify the new address too.
    try:
        await two_factor.invalidate(session, user)
        await two_factor.commit(session)
    except IntegrityError as exc:
        await session.rollback()
        if unique_conflict(exc, {"ix_users_email", "uq_users_email_lower"}):
            raise HTTPException(409, "Email is already in use.") from None
        raise
    await session.refresh(user)
    return await to_user_response(session, user)


@router.post("/email-change/cancel", status_code=204, dependencies=[Depends(source_limit)])
async def cancel_email_change(payload: ChallengeTokenRequest, request: Request,
                             session: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)):
    if not allowed_origin(request):
        raise HTTPException(403, "Invalid email change request.")
    # The account lock serializes cancellation with confirmation and resend.
    await session.execute(delete(TwoFactorOperation).where(
        TwoFactorOperation.user_id == user.id, TwoFactorOperation.purpose == "email_new",
        TwoFactorOperation.token_hash == hash_token(payload.challenge_token)))
    await session.commit()


async def avatar_account_limit(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    session: AsyncSession = Depends(get_db),
):
    # Charge a signed identity before the account lock, using the same connection.
    # get_current_user still enforces existence, revocation, and deletion barriers.
    if credentials is None:
        return
    try:
        identity = UUID(decode_access_token(credentials.credentials)["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return
    await quota(session, "avatar:" + str(identity), 10, window_seconds=900)
    await session.commit()


@router.post(
    "/avatar",
    response_model=ProfileResponse,
    dependencies=[Depends(source_limit), Depends(avatar_account_limit)],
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
) -> ProfileResponse:
    data = await file.read(MAX_AVATAR_BYTES + 1)
    try:
        processed = await process_avatar_async(data, file.content_type or "")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    finally:
        await file.close()
    current_user.avatar_data = processed
    current_user.avatar_content_type = "image/webp"
    session.add(current_user)
    await session.commit()
    await session.refresh(current_user)
    return await to_user_response(session, current_user)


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
