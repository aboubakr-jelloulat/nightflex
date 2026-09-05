from typing import List
from uuid import UUID
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from src.infrastructure.repositories.comment_repository import CommentRepository
from src.application.comment import CommentService
from src.infrastructure.connection import get_async_session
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

@router.post("/", response_model=CommentResponse, status_code=status.HTTP_201_CREATED)
async def create_comment(data: CommentCreate, service: CommentService = Depends(get_comment_service)):
    """Create a new comment"""

    return await service.create_comment(data)



@router.get("/movie/{movie_id}", response_model=CommentListResponse)
async def get_movie_comments(movie_id: UUID, offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100), service: CommentService = Depends(get_comment_service),):
    """Get all comments for a movie"""

    return await service.get_movie_comments(movie_id, offset, limit)


@router.get("/{comment_id}", response_model=CommentResponse)
async def get_comment(comment_id: UUID, service: CommentService = Depends(get_comment_service)):
    """Get a comment by ID"""

    return await service.get_comment(comment_id)

@router.get("/user/{user_id}", response_model=CommentListResponse)
async def get_user_comments(user_id: UUID, offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100), service: CommentService = Depends(get_comment_service)):
    """Get all comments for a user"""

    return await service.get_user_comments(user_id, offset, limit)


@router.patch("/{comment_id}", response_model=CommentResponse)
async def update_comment(comment_id: UUID, data: CommentUpdate, service: CommentService = Depends(get_comment_service)):
    """Update a comment"""

    return await service.update_comment(comment_id, data)


@router.delete("/{comment_id}", response_model=str)
async def delete_comment(comment_id: UUID, service: CommentService = Depends(get_comment_service)):
    """Delete a comment"""

    return await service.delete_comment(comment_id)