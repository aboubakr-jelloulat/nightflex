from typing import Optional, List, Tuple
from uuid import UUID
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from src.core.Models.comment import Comment
from src.core.Schemas.comment import CommentCreate, CommentUpdate
from sqlalchemy.exc import IntegrityError
class CommentRepository:
    def __init__(self, session: AsyncSession):
        self.session = session


    async def create(self, request: CommentCreate, user_id: UUID, username: str) -> Comment:
        """Create a new Comment"""
        comment = Comment(
            user_id = user_id,
            username = username,
            movie_id = request.movie_id,
            content = request.content
        ) # comment = Comment(**request.model_dump())
        self.session.add(comment)
        try:
            await self.session.commit()
        except IntegrityError:
            await self.session.rollback() # cancels all pending changes and reverts to the previous state.
            raise 
        await self.session.refresh(comment)# reloads the object from the database with the current data Get Latest Database State
        return comment
    


    async def get_comments_by_movie(self, movie_id: UUID, 
            offset: int = 0, limit: int = 10) -> Tuple[List[Comment], int]:
        """Get comments for a movie with pagination"""
        count_result = await self.session.execute(select(func.count()).where(Comment.movie_id == movie_id))
        total = count_result.scalar()
        result = await self.session.execute(select(Comment)
                .where(Comment.movie_id == movie_id)
                .order_by(Comment.created_at.desc())
                .offset(offset)
                .limit(limit))
        comment = result.scalars().all()

        return comment, total


    async def get_comments_by_user(self, user_id: UUID,
            offset: int = 0, limit: int = 10) -> Tuple[List[Comment], int]:
        """Get comments for a user with pagination"""
        count_result = await self.session.execute(select(func.count()).where(Comment.user_id == user_id))
        total = count_result.scalar()
        result = await self.session.execute(select(Comment)
                .where(Comment.user_id == user_id)
                .order_by(Comment.created_at.desc())
                .offset(offset)
                .limit(limit))
        comment = result.scalars().all()

        return comment, total

    async def get_comment_by_id(self, comment_id: UUID) -> Optional[Comment]:
        """Get a comment by ID"""
        result = await self.session.execute(select(Comment).where(Comment.id == comment_id))
        
        return result.scalar_one_or_none()
    

    async def update(self, comment_id: UUID, request: CommentUpdate) -> Optional[Comment]:
        """Update a comment"""
        comment_from_db = await self.get_comment_by_id(comment_id)
        if not comment_from_db:
            return None
        if request.content is not None:
            comment_from_db.content = request.content
        
        await self.session.commit()
        await self.session.refresh(comment_from_db)
        
        return comment_from_db


    async def delete(self, comment_id: UUID) -> bool:
        """"Delete a comment"""
        comment_from_db = await self.get_comment_by_id(comment_id)
        if not comment_from_db:
            return False
        
        await self.session.delete(comment_from_db)
        await self.session.commit()

        return True