from typing import List, Tuple
from uuid import UUID
from fastapi import HTTPException, status
from src.infrastructure.repositories.comment_repository import CommentRepository
from src.core.Schemas.comment import (
    CommentCreate, 
    CommentUpdate, 
    CommentResponse, 
    CommentListResponse
)
from src.core.auth import CurrentUser

class CommentService:
    """Comment Business logic """
    def __init__(self, repository: CommentRepository):
        self.repository = repository
    
    # model_validate: it automatically converts database objects (SQLAlchemy) to API response models with validation.
    async def create_comment(self, data: CommentCreate, user: CurrentUser) -> CommentResponse:
        """Create a new comment""" 
        db_comment = await self.repository.create(data, user.user_id, user.username)
        return CommentResponse.model_validate(db_comment)


    async def get_movie_comments(self, movie_id: UUID,
            offset: int = 0, limit: int = 10) -> CommentListResponse:
        """Get comments for a movie"""
        comments, total = await self.repository.get_comments_by_movie(movie_id, offset, limit)
        
        return CommentListResponse(
            items=[CommentResponse.model_validate(c) for c in comments],
            total=total,
            skip=offset,
            limit=limit,
            has_more=(offset + len(comments)) < total
        )


    async def get_user_comments(self, user_id: UUID,
            offset: int = 0, limit: int = 10) -> CommentListResponse:
        """Get comments for a user"""
        comments, total = await self.repository.get_comments_by_user(user_id, offset, limit)

        return CommentListResponse(
            items=[CommentResponse.model_validate(c) for c in comments],
            total=total,
            skip=offset,
            limit=limit,
            has_more=(offset + len(comments)) < total
        )


    async def update_comment(self, comment_id: UUID, data: CommentUpdate, user_id: UUID) -> CommentResponse:
        """Update a comment"""
        existing = await self.repository.get_comment_by_id(comment_id)
        if not existing:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Comment not found"
            )
        if existing.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not your comment"
            )
        db_comment = await self.repository.update(comment_id, data)
        if not db_comment:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Comment not found"
            )
        return CommentResponse.model_validate(db_comment)
    
    async def delete_comment(self, comment_id: UUID, user_id: UUID) -> str:
        """Delete a comment"""
        existing = await self.repository.get_comment_by_id(comment_id)
        if not existing:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Comment not found"
            )
        if existing.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not your comment"
            )
        deleted = await self.repository.delete(comment_id)
        if not deleted:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Comment not found"
            )
        return f"Comment with ID {comment_id} deleted successfully"