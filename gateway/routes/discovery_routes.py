import logging
import os
from contextlib import asynccontextmanager
from typing import Literal
import httpx
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query
from middleware.auth import get_current_user

DISCOVERY_SERVICE_URL = os.getenv("DISCOVERY_SERVICE_URL")
if not DISCOVERY_SERVICE_URL:
    raise RuntimeError("DISCOVERY_SERVICE_URL is not set")

DISCOVERY_SERVICE_URL = DISCOVERY_SERVICE_URL.rstrip("/")

router = APIRouter(prefix="/api/movies", tags=["API Gateway Discovery"])

http_client = httpx.AsyncClient(base_url=DISCOVERY_SERVICE_URL, timeout=httpx.Timeout(connect=3.0, read=10.0, write=10.0, pool=3.0))

async def forward_get(path: str, params: dict, user_id: str | None = None) -> dict:
    headers = {"X-User-Id": user_id} if user_id else {}

    try:
        response = await http_client.get(f"/api/v1/movies{path}", params=params, headers=headers)
    except httpx.TimeoutException:
        raise HTTPException(status_code=504, detail="Discovery service timed out")
    except httpx.RequestError as exc:
        raise HTTPException(status_code=503, detail="Discovery service unavailable")
    if response.status_code != 200:
        raise HTTPException(status_code=502, detail="Discovery request failed")

    try:
        return response.json()
    except ValueError:
        raise HTTPException(status_code=502, detail="Invalid response from discovery service")


@router.get("/popular")
async def popular(page: int = Query(1, ge=1, le=500)):
    return await forward_get("/popular", {"page": page})


@router.get("/top-rated")
async def top_rated(page: int = Query(1, ge=1, le=500)):
    return await forward_get("/top-rated", {"page": page})


@router.get("/trending")
async def trending(time_window: Literal["day", "week"] = Query("week"), page: int = Query(1, ge=1, le=500)):
    return await forward_get("/trending", {"time_window": time_window, "page": page})


@router.get("/latest")
async def latest():
    return await forward_get("/latest", {})


@router.get("/search")
async def search(query: str = Query(..., min_length=1, max_length=100), page: int = Query(1, ge=1, le=500), user_id: str = Depends(get_current_user)):
    return await forward_get("/search", {"query": query, "page": page}, user_id)


@asynccontextmanager
async def discovery_lifespan(app: FastAPI):
    """Attach to the main app lifespan to guarantee the client closes cleanly."""
    yield
    await http_client.aclose()
