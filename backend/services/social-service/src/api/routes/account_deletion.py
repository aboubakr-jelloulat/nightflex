"""Internal, purpose-authorized, idempotent deletion of one user's social data."""
import os
from uuid import UUID
import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from src.infrastructure.connection import get_async_session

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
    await session.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:user_id, 0))"), {"user_id": str(user_id)})
    await session.execute(text("INSERT INTO social.deleted_accounts (user_id) VALUES (:user_id) ON CONFLICT DO NOTHING"), {"user_id": user_id})
    for table in ("comments", "saved_movies", "watch_history"):
        await session.execute(text(f"DELETE FROM social.{table} WHERE user_id = :user_id"), {"user_id": user_id})
    await session.commit()
    return Response(status_code=204)
