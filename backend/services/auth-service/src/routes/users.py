from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.database import get_db
from src.core.security import sign_avatar_url
from src.models.user import User
from src.routes.profile import AVATAR_TTL_SECONDS, get_current_user
from src.schemas.auth import PublicProfileResponse

router = APIRouter(prefix="/api/v1/users", tags=["users"])


def to_public_profile_response(user: User) -> PublicProfileResponse:
    data = PublicProfileResponse.model_validate(user)
    if user.has_avatar:
        expires = int(datetime.now(timezone.utc).timestamp()) + AVATAR_TTL_SECONDS
        data.avatar_url = sign_avatar_url(str(user.id), expires)
    return data


@router.get(
    "/by-id/{user_id}",
    response_model=PublicProfileResponse,
    responses={401: {"description": "not authenticated"}, 404: {"description": "user not found"}},
)
async def get_public_profile_by_id(
    user_id: UUID,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> PublicProfileResponse:
    user = await session.get(User, user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="user not found")
    return to_public_profile_response(user)


@router.get(
    "/{username}",
    response_model=PublicProfileResponse,
    responses={
        401: {"description": "not authenticated"},
        404: {"description": "user not found"},
    },
)
async def get_public_profile(
    username: str,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_db),
) -> PublicProfileResponse:
    result = await session.execute(select(User).where(User.username == username))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="user not found",
        )
    return to_public_profile_response(user)
