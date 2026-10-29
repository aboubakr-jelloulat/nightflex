from uuid import UUID
from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.ext.asyncio import AsyncSession
from src.infrastructure.repositories.watch_history_repository import WatchHistoryRepository
from src.application.watch_history import WatchHistoryService
from src.infrastructure.connection import get_async_session
from src.core.auth import get_current_user, CurrentUser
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
async def create_watch_history(data: WatchHistoryCreate, user: CurrentUser = Depends(get_current_user), service: WatchHistoryService = Depends(get_watch_history_service)):
    """Create a new watch history entry"""

    return await service.create_watch_history(data, user)


@router.get("/me", response_model=WatchHistoryListResponse)
async def get_my_watch_history(user: CurrentUser = Depends(get_current_user), offset: int = Query(0, ge=0),limit: int = Query(20, ge=1, le=100), service: WatchHistoryService = Depends(get_watch_history_service),):
    """Get paginated watch history for the authenticated user"""

    return await service.get_user_watch_history(user.user_id, offset, limit)


@router.get("/me/movie/{tmdb_id}", response_model=WatchHistoryResponse | None)
async def get_my_movie_progress(tmdb_id: int = Path(..., gt=0), user: CurrentUser = Depends(get_current_user), service: WatchHistoryService = Depends(get_watch_history_service)):
    """Get the authenticated user's progress for a specific movie, if any."""

    return await service.get_user_movie_progress(user.user_id, tmdb_id)

@router.patch("/{watch_history_id}", response_model=WatchHistoryResponse)
async def update_watch_history(watch_history_id: UUID, data: WatchHistoryUpdate, user: CurrentUser = Depends(get_current_user), service: WatchHistoryService = Depends(get_watch_history_service)):
    """Update progress or completed status"""

    return await service.update_watch_history(watch_history_id, data, user.user_id)


@router.delete("/{watch_history_id}", response_model=str)
async def delete_watch_history(watch_history_id: UUID, user: CurrentUser = Depends(get_current_user), service: WatchHistoryService = Depends(get_watch_history_service)):
    """Delete a watch history entry"""

    return await service.delete_watch_history(watch_history_id, user.user_id)
