"""Internal, purpose-authorized, idempotent deletion of one user's social data."""
import os
from uuid import UUID
import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession
from src.infrastructure.connection import get_async_session
from src.core.Models.comment import Comment
from src.core.Models.deleted_account import DeletedAccount
from src.core.Models.saved_movie import SavedMovie
from src.core.Models.watch_history import WatchHistory

router = APIRouter()


@router.delete("/internal/account-data/{user_id}", status_code=204)
async def delete_account_data(user_id: UUID, request: Request, session: AsyncSession = Depends(get_async_session)):
    authorization = request.headers.get("authorization", "")
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Cleanup authorization required.")
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            check = await client.post(os.getenv("AUTH_SERVICE_URL", "http://auth-service:8000").rstrip("/") + "/internal/deletion/validate",
                headers={"Authorization": authorization})
        if check.status_code != 200 or check.json().get("user_id") != str(user_id):
            raise HTTPException(403, "Cleanup not authorized.")
    except (httpx.HTTPError, ValueError):
        raise HTTPException(503, "Cleanup verification unavailable.") from None
    await session.execute(select(func.pg_advisory_xact_lock(func.hashtextextended(str(user_id), 0))))
    await session.execute(pg_insert(DeletedAccount).values(user_id=user_id).on_conflict_do_nothing())
    for model in (Comment, SavedMovie, WatchHistory):
        await session.execute(delete(model).where(model.user_id == user_id))
    await session.commit()
    return Response(status_code=204)
