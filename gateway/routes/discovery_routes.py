import os
import logging
import httpx
from fastapi import APIRouter, HTTPException, Query, Depends
from middleware.auth import get_current_user

DISCOVERY_SERVICE_URL = os.getenv("DISCOVERY_SERVICE_URL")
if not DISCOVERY_SERVICE_URL:
    raise RuntimeError("DISCOVERY_SERVICE_URL is not set")

http_client = httpx.AsyncClient(timeout=10.0)

router = APIRouter(prefix="/api/movies", tags=["Discovery"])


async def forward_get(path: str, params: dict, user_id: str | None = None):
    headers = {"X-User-Id": user_id} if user_id else {}
    try:
        response = await http_client.get(f"{DISCOVERY_SERVICE_URL}/movies{path}" ,params=params, headers=headers)
    except httpx.RequestError:
        raise HTTPException(status_code=503, detail="Discovery service unavailable")

    if response.status_code != 200:
        raise HTTPException(status_code=response.status_code, detail="Discovery request failed")

    return response.json()


@router.get("/popular")
async def popular(page: int = Query(1, ge=1)):
    return await forward_get("/popular", {"page": page})


@router.get("/top-rated")
async def top_rated(page: int = Query(1, ge=1)):
    return await forward_get("/top-rated", {"page": page})


@router.get("/trending")
async def trending(time_window: str = Query("week", regex="^(day|week)$"), page: int = Query(1, ge=1)):
    return await forward_get("/trending", {"time_window": time_window, "page": page})


@router.get("/latest")
async def latest(user_id: str = Depends(get_current_user)):
    return await forward_get("/latest", {}, user_id)


@router.get("/search")
async def search(
    query: str = Query(..., min_length=1, max_length=100),
    page: int = Query(1, ge=1), user_id: str = Depends(get_current_user)):

    return await forward_get("/search", {"query": query, "page": page}, user_id)
