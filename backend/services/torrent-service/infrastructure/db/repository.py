from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.db.models import DownloadedMovie


async def get_by_tmdb_id(db: AsyncSession, tmdb_id: int) -> Optional[DownloadedMovie]:
    return await db.get(DownloadedMovie, tmdb_id)


async def get_by_info_hash(db: AsyncSession, info_hash: str) -> Optional[DownloadedMovie]:
    result = await db.execute(
        select(DownloadedMovie).where(DownloadedMovie.info_hash == info_hash)
    )
    return result.scalar_one_or_none()


async def create_downloading_record(
    db: AsyncSession,
    *,
    tmdb_id: int,
    title: str,
    year: Optional[int],
    info_hash: str,
    source_type: str,
    magnet_link: Optional[str] = None,
    torrent_url: Optional[str] = None,
    size_bytes: Optional[int] = None,
) -> DownloadedMovie:
    """
    Insert a new row when a download is starting.
    Caller is responsible for having already checked get_by_tmdb_id to avoid
    duplicate inserts (tmdb_id is the PK, so a duplicate insert will raise).
    """
    movie = DownloadedMovie(
        tmdb_id=tmdb_id,
        title=title,
        year=year,
        info_hash=info_hash,
        source_type=source_type,
        magnet_link=magnet_link,
        torrent_url=torrent_url,
        size_bytes=size_bytes,
        status="downloading",
        downloaded_bytes=0,
        retry_count=0,
    )
    db.add(movie)
    await db.commit()
    await db.refresh(movie)
    return movie
get_by_tmdb_id

async def mark_completed(
    db: AsyncSession,
    *,
    tmdb_id: int,
    file_path: str,
    file_name: str,
    size_bytes: Optional[int] = None,
) -> Optional[DownloadedMovie]:
    movie = await get_by_tmdb_id(db, tmdb_id)
    if movie is None:
        return None
    movie.status = "streamable"
    movie.file_path = file_path
    movie.file_name = file_name
    if size_bytes is not None:
        movie.size_bytes = size_bytes
        movie.downloaded_bytes = size_bytes
    movie.completed_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(movie)
    return movie


async def mark_failed(
    db: AsyncSession,
    *,
    tmdb_id: int,
    error_message: str,
) -> Optional[DownloadedMovie]:
    movie = await get_by_tmdb_id(db, tmdb_id)
    if movie is None:
        return None
    movie.status = "error"
    movie.error_message = error_message
    movie.retry_count = (movie.retry_count or 0) + 1
    await db.commit()
    await db.refresh(movie)
    return movie


async def touch_last_accessed(db: AsyncSession, *, tmdb_id: int) -> None:
    """Call this whenever a stream request is served, to drive 30-day cleanup."""
    movie = await get_by_tmdb_id(db, tmdb_id)
    if movie is None:
        return
    movie.last_accessed_at = datetime.now(timezone.utc)
    await db.commit()
