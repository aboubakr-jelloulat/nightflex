from uuid import UUID
from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from src.infrastructure.repositories.watch_history_repository import WatchHistoryRepository
from src.application.watch_history import WatchHistoryService
from src.infrastructure.connection import get_async_session
from src.core.Schemas.watch_history import (
    WatchHistoryCreate,
    WatchHistoryUpdate,
    WatchHistoryResponse,
    WatchHistoryListResponse,
)

router = APIRouter(prefix="/watch-history", tags=["Watch History"])


def get_watch_history_service(session: AsyncSession = Depends(get_async_session)):
    repository = WatchHistoryRepository(session)
    return WatchHistoryService(repository)


@router.post("/", response_model=WatchHistoryResponse, status_code=status.HTTP_201_CREATED)
async def create_watch_history(data: WatchHistoryCreate, service: WatchHistoryService = Depends(get_watch_history_service)):
    """Create a new watch history entry"""

    return await service.create_watch_history(data)


@router.get("/user/{user_id}", response_model=WatchHistoryListResponse)
async def get_user_watch_history(user_id: UUID, offset: int = Query(0, ge=0),limit: int = Query(20, ge=1, le=100), service: WatchHistoryService = Depends(get_watch_history_service),):
    """Get paginated watch history for a user"""

    return await service.get_user_watch_history(user_id, offset, limit)


@router.get("/user/{user_id}/movie/{movie_id}", response_model=WatchHistoryResponse)
async def get_user_movie_progress(user_id: UUID, movie_id: UUID, service: WatchHistoryService = Depends(get_watch_history_service)):
    """Get a user progress for a specific movie"""

    return await service.get_user_movie_progress(user_id, movie_id)


@router.get("/{watch_history_id}", response_model=WatchHistoryResponse)
async def get_watch_history(watch_history_id: UUID, service: WatchHistoryService = Depends(get_watch_history_service)):
    """Get a watch history entry by ID"""

    return await service.get_watch_history_by_id(watch_history_id)


@router.patch("/{watch_history_id}", response_model=WatchHistoryResponse)
async def update_watch_history(watch_history_id: UUID, data: WatchHistoryUpdate, service: WatchHistoryService = Depends(get_watch_history_service)):
    """Update progress or completed status"""

    return await service.update_watch_history(watch_history_id, data)


@router.delete("/{watch_history_id}", response_model=str)
async def delete_watch_history(watch_history_id: UUID, service: WatchHistoryService = Depends(get_watch_history_service)):
    """Delete a watch history entry"""

    return await service.delete_watch_history(watch_history_id)
