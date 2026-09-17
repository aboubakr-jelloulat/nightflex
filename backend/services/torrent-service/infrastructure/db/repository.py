from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from infrastructure.db.models import DownloadedMovie


async def get_by_tmdb_id(db: AsyncSession, tmdb_id: int) -> Optional[DownloadedMovie]:
    return await db.get(DownloadedMovie, tmdb_id)


async def create_downloading_record(
    db: AsyncSession,
    *,
    tmdb_id: int,
    title: str,
    year: Optional[int],
    source_type: str,
    magnet_link: Optional[str] = None,
    torrent_url: Optional[str] = None,
    size_bytes: Optional[int] = None,
    file_path: Optional[str] = None,
) -> DownloadedMovie:

    movie = DownloadedMovie(
        tmdb_id=tmdb_id,
        title=title,
        year=year,
        source_type=source_type,
        magnet_link=magnet_link,
        torrent_url=torrent_url,
        size_bytes=size_bytes,
        file_path=file_path,
        status="downloading",
        downloaded_bytes=0,
        retry_count=0,
    )
    db.add(movie)
    await db.commit()
    await db.refresh(movie)
    return movie


async def mark_streamable(
    db: AsyncSession,
    *,
    tmdb_id: int,
    file_path: str,
    file_name: str,
) -> Optional[DownloadedMovie]:

    movie = await get_by_tmdb_id(db, tmdb_id)
    if movie is None:
        return None
    if movie.status not in ("streamable", "complete"):
        movie.status = "streamable"
    movie.file_path = file_path
    movie.file_name = file_name
    await db.commit()
    await db.refresh(movie)
    return movie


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
    movie.status = "complete"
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


async def mark_cancelled(db: AsyncSession, *, tmdb_id: int) -> Optional[DownloadedMovie]:
    """Record that an incomplete user-initiated download was stopped."""
    movie = await get_by_tmdb_id(db, tmdb_id)
    if movie is None:
        return None
    movie.status = "cancelled"
    movie.error_message = None
    # Preserve the partial torrent path. Libtorrent rechecks these pieces when
    # the same save directory is used for a later resume.
    await db.commit()
    await db.refresh(movie)
    return movie


async def prepare_download(
    db: AsyncSession,
    *,
    tmdb_id: int,
    file_path: str,
) -> Optional[DownloadedMovie]:
    """Mark an existing record active while retaining verified partial bytes."""
    movie = await get_by_tmdb_id(db, tmdb_id)
    if movie is None:
        return None
    movie.status = "downloading"
    movie.error_message = None
    movie.file_path = file_path
    await db.commit()
    await db.refresh(movie)
    return movie


async def update_download_progress(
    db: AsyncSession,
    *,
    tmdb_id: int,
    downloaded_bytes: int,
    size_bytes: int | None,
) -> Optional[DownloadedMovie]:
    movie = await get_by_tmdb_id(db, tmdb_id)
    if movie is None:
        return None
    movie.status = "downloading"
    movie.downloaded_bytes = max(0, downloaded_bytes)
    if size_bytes and size_bytes > 0:
        movie.size_bytes = size_bytes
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


async def get_stale_movies(db: AsyncSession, *, older_than: datetime) -> list[DownloadedMovie]:
    # this get the stale movie to be cleanedup
    result = await db.execute(
        select(DownloadedMovie).where(
            DownloadedMovie.status.in_(("streamable", "complete")),
            or_(
                DownloadedMovie.last_accessed_at < older_than,
                and_(
                    DownloadedMovie.last_accessed_at.is_(None),
                    DownloadedMovie.completed_at < older_than,
                ),
            ),
        )
    )
    return list(result.scalars().all())


async def delete_movie(db: AsyncSession, *, tmdb_id: int) -> None: # selfexplanatory method
    movie = await get_by_tmdb_id(db, tmdb_id)
    if movie is None:
        return
    await db.delete(movie)
    await db.commit()
