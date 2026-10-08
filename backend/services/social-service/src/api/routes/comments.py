from typing import List
from uuid import UUID
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from src.infrastructure.repositories.comment_repository import CommentRepository
from src.application.comment import CommentService
from src.infrastructure.connection import get_async_session
from src.core.auth import get_current_user, CurrentUser
from src.infrastructure.comment_rate_limit import enforce_comment_write_limit
from src.core.Schemas.comment import (
    CommentCreate, 
    CommentUpdate, 
    CommentResponse, 
    CommentListResponse
)

router = APIRouter(prefix="/comments", tags=["Comments"])
 
def get_comment_service(session: AsyncSession = Depends(get_async_session)):
    repository = CommentRepository(session)
    return CommentService(repository)


async def rate_limited_comment_create(
    user: CurrentUser = Depends(get_current_user),
) -> CurrentUser:
    await enforce_comment_write_limit(user.user_id, "create")
    return user


async def rate_limited_comment_update(
    user: CurrentUser = Depends(get_current_user),
) -> CurrentUser:
    await enforce_comment_write_limit(user.user_id, "update")
    return user

@router.post("/", response_model=CommentResponse, status_code=status.HTTP_201_CREATED)
async def create_comment(data: CommentCreate, user: CurrentUser = Depends(rate_limited_comment_create), service: CommentService = Depends(get_comment_service)):
    """Create a new comment"""

    return await service.create_comment(data, user)


@router.get("/me", response_model=CommentListResponse)
async def get_my_comments(user: CurrentUser = Depends(get_current_user), offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100), service: CommentService = Depends(get_comment_service),):
    """Get all comments for the authenticated user"""

    return await service.get_user_comments(user.user_id, offset, limit)


@router.get("/movie/{tmdb_id}", response_model=CommentListResponse)
async def get_movie_comments(tmdb_id: int, user: CurrentUser = Depends(get_current_user), offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100), service: CommentService = Depends(get_comment_service),):
    """Get all comments for a movie"""

    return await service.get_movie_comments(tmdb_id, offset, limit)


@router.patch("/{comment_id}", response_model=CommentResponse)
async def update_comment(comment_id: UUID, data: CommentUpdate, user: CurrentUser = Depends(rate_limited_comment_update), service: CommentService = Depends(get_comment_service)):
    """Update a comment"""

    return await service.update_comment(comment_id, data, user.user_id)


@router.delete("/{comment_id}", response_model=str)
async def delete_comment(comment_id: UUID, user: CurrentUser = Depends(get_current_user), service: CommentService = Depends(get_comment_service)):
    """Delete a comment"""

    return await service.delete_comment(comment_id, user.user_id)
