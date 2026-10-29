from typing import Optional, List, Tuple
from uuid import UUID
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError
from src.core.Models.saved_movie import SavedMovie
from src.core.Schemas.saved_movie import SavedMovieCreate


class SavedMovieRepository:
    def __init__(self, session: AsyncSession):
        self.session = session


    async def create(self, request: SavedMovieCreate, user_id: UUID) -> SavedMovie:
        """Create a new SavedMovie"""
        saved_movie = SavedMovie(
            user_id=user_id,
            tmdb_id=request.tmdb_id,
            movie_title=request.movie_title,
            movie_poster_path=request.movie_poster_path,
            magnet_uri=request.magnet_uri,
            torrent_url=request.torrent_url
        )
        self.session.add(saved_movie)
        try:
            await self.session.commit()
        except IntegrityError:
            await self.session.rollback()
            raise
        await self.session.refresh(saved_movie)
        return saved_movie


    async def get_saved_movies_by_user(self, user_id: UUID,
            offset: int = 0, limit: int = 10) -> Tuple[List[SavedMovie], int]:
        """Get saved movies for a user with pagination"""
        count_result = await self.session.execute(
            select(func.count()).where(SavedMovie.user_id == user_id)
        )
        total = count_result.scalar()
        result = await self.session.execute(
            select(SavedMovie)
            .where(SavedMovie.user_id == user_id)
            .order_by(SavedMovie.tmdb_id.desc())
            .offset(offset)
            .limit(limit)
        )
        return result.scalars().all(), total


    async def get_saved_movie_by_id(self, saved_movie_id: UUID) -> Optional[SavedMovie]:
        """Get a saved movie by ID"""
        result = await self.session.execute(
            select(SavedMovie).where(SavedMovie.id == saved_movie_id)
        )
        return result.scalar_one_or_none()


    async def get_saved_movie_by_user_and_tmdb(self, user_id: UUID, tmdb_id: int) -> Optional[SavedMovie]:
        """Get a saved movie by user_id and tmdb_id"""
        result = await self.session.execute(
            select(SavedMovie)
            .where(SavedMovie.user_id == user_id)
            .where(SavedMovie.tmdb_id == tmdb_id)
        )
        return result.scalar_one_or_none()


    async def delete(self, saved_movie_id: UUID) -> bool:
        """Delete a saved movie"""
        saved_movie_from_db = await self.get_saved_movie_by_id(saved_movie_id)
        if not saved_movie_from_db:
            return False
        await self.session.delete(saved_movie_from_db)
        await self.session.commit()
        return True
