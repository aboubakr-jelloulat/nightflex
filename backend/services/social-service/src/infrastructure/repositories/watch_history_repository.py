from typing import Optional, List, Tuple
from uuid import UUID
from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from src.core.Models.watch_history import WatchHistory
from src.core.Schemas.watch_history import WatchHistoryCreate, WatchHistoryUpdate


class WatchHistoryRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, request: WatchHistoryCreate, user_id: UUID) -> WatchHistory:
        """Create a new watch history entry"""
        watch_history = WatchHistory(
            user_id=user_id,
            **request.model_dump()
        )
        self.session.add(watch_history)
        try:
            await self.session.commit()
        except IntegrityError:
            await self.session.rollback()
            raise
        await self.session.refresh(watch_history)

        return watch_history

    async def get_by_id(self, watch_history_id: UUID) -> Optional[WatchHistory]:
        """Get a watch history entry by ID"""
        result = await self.session.execute(select(WatchHistory)
            .where(WatchHistory.id == watch_history_id))
        
        return result.scalar_one_or_none()

    async def get_by_user_and_movie(self, user_id: UUID, tmdb_id: int) -> Optional[WatchHistory]:
        """Get a single watch history entry for a user/movie pair"""
        result = await self.session.execute(select(WatchHistory)
                .where(WatchHistory.user_id == user_id, WatchHistory.tmdb_id == tmdb_id))
        
        return result.scalar_one_or_none()

    async def get_by_user(self, user_id: UUID, offset: int = 0, limit: int = 20) -> Tuple[List[WatchHistory], int]:
        """Get paginated watch history for a user"""
        count_result = await self.session.execute(select(func.count()).where(WatchHistory.user_id == user_id))
        
        total = count_result.scalar()

        result = await self.session.execute(
            select(WatchHistory)
            .where(WatchHistory.user_id == user_id)
            .order_by(WatchHistory.last_watched_at.desc())
            .offset(offset)
            .limit(limit)
        )
        items = result.scalars().all()

        return items, total

    async def update(self, watch_history_id: UUID, request: WatchHistoryUpdate) -> Optional[WatchHistory]:
        """Update progress/completed on a watch history entry"""
        watch_history = await self.get_by_id(watch_history_id)
        if not watch_history:
            return None

        if request.progress_seconds is not None:
            watch_history.progress_seconds = request.progress_seconds
        if request.completed is not None:
            watch_history.completed = request.completed
        if request.magnet_uri is not None:
            watch_history.magnet_uri = request.magnet_uri
        if request.torrent_url is not None:
            watch_history.torrent_url = request.torrent_url

        watch_history.last_watched_at = func.now()

        await self.session.commit()
        await self.session.refresh(watch_history)

        return watch_history

    async def delete(self, watch_history_id: UUID) -> bool:
        """Delete a watch history entry"""
        watch_history = await self.get_by_id(watch_history_id)
        if not watch_history:
            return False

        await self.session.delete(watch_history)
        await self.session.commit()

        return True