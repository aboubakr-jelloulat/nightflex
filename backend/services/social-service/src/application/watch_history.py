from uuid import UUID
from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from src.infrastructure.repositories.watch_history_repository import WatchHistoryRepository
from src.core.Schemas.watch_history import (
    WatchHistoryCreate,
    WatchHistoryListResponse,
    WatchHistoryUpdate,
    WatchHistoryResponse,
)
from src.core.auth import CurrentUser


class WatchHistoryService:
    """Watch history business logic"""

    def __init__(self, repository: WatchHistoryRepository):
        self.repository = repository

    async def create_watch_history(self, data: WatchHistoryCreate, user: CurrentUser) -> WatchHistoryResponse:
        """Create a new watch history entry"""
        try:
            db_watch_history = await self.repository.create(data, user.user_id)
        except IntegrityError:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Watch history already exists for this user/movie. Use PATCH to update progress instead.",
            )
        
        return WatchHistoryResponse.model_validate(db_watch_history)


    async def get_user_watch_history(self, user_id: UUID, offset: int = 0, limit: int = 20) -> WatchHistoryListResponse:
        """Get paginated watch history for a user"""
        items, total = await self.repository.get_by_user(user_id, offset, limit)

        return WatchHistoryListResponse(
            items=[WatchHistoryResponse.model_validate(item) for item in items],
            total=total,
            skip=offset,
            limit=limit,
            has_more=(offset + len(items)) < total
        )
    


    async def get_user_movie_progress(self, user_id: UUID, tmdb_id: int) -> WatchHistoryResponse:
        """Get progress for a specific user/movie pair"""
        db_watch_history = await self.repository.get_by_user_and_movie(user_id, tmdb_id)
        if not db_watch_history:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No watch history found for this user/movie",
            )
        
        return WatchHistoryResponse.model_validate(db_watch_history)



    async def update_watch_history(self, watch_history_id: UUID, data: WatchHistoryUpdate, user_id: UUID) -> WatchHistoryResponse:
        """Update progress or completed status"""
        existing = await self.repository.get_by_id(watch_history_id)
        if not existing:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Watch history not found",
            )
        if existing.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not your watch history",
            )

        db_watch_history = await self.repository.update(watch_history_id, data)
        if not db_watch_history:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Watch history not found",
            )
        
        return WatchHistoryResponse.model_validate(db_watch_history)


    async def delete_watch_history(self, watch_history_id: UUID, user_id: UUID) -> str:
        """Delete a watch history entry"""
        existing = await self.repository.get_by_id(watch_history_id)
        if not existing:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Watch history not found",
            )
        if existing.user_id != user_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not your watch history",
            )

        deleted = await self.repository.delete(watch_history_id)
        if not deleted:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Watch history not found",
            )
        
        return f"Watch history with ID {watch_history_id} deleted successfully"