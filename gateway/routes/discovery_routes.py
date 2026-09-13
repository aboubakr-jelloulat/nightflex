import os
from contextlib import asynccontextmanager
from typing import Literal, Optional

import httpx
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query
from middleware.auth import get_current_user
from dotenv import load_dotenv

load_dotenv()

router = APIRouter(prefix="/api/movies", tags=["Discovery"])

_http_client: Optional[httpx.AsyncClient] = None


def get_http_client() -> httpx.AsyncClient:
    if _http_client is None:
        raise HTTPException(status_code=503, detail="Discovery service not initialized")
    return _http_client


@asynccontextmanager
async def discovery_lifespan(app: FastAPI):
    global _http_client

    base_url = os.getenv("DISCOVERY_SERVICE_URL")
    if not base_url:
        raise RuntimeError("DISCOVERY_SERVICE_URL is not set")
    base_url = base_url.rstrip("/")

    _http_client = httpx.AsyncClient(base_url=base_url, timeout=httpx.Timeout(connect=3.0, read=10.0, write=10.0, pool=3.0))
    try:
        yield
    finally:
        await _http_client.aclose()
        _http_client = None



async def forward_get(path: str, params: dict, user_id: str | None = None) -> dict:
    headers = {"X-User-Id": str(user_id)} if user_id else {}

    client = get_http_client()
    try:
        response = await client.get(f"/api/v1/movies{path}", params=params, headers=headers)
    except httpx.HTTPError as exc:
        raise _translate_httpx_error(exc) from exc
    if response.status_code != 200:
        raise HTTPException(status_code=502, detail="Discovery request failed")

    try:
        return response.json()
    except ValueError:
        raise HTTPException(status_code=502, detail="Invalid response from discovery service")


def _translate_httpx_error(exc: httpx.HTTPError) -> HTTPException:
    if isinstance(exc, httpx.TimeoutException):
        return HTTPException(status_code=504, detail="Discovery service timed out")
    if isinstance(exc, httpx.RequestError):
        return HTTPException(status_code=503, detail="Discovery service unavailable")
    return HTTPException(status_code=502, detail="Discovery request failed")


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


# @router.get("/search")
# async def search(query: str = Query(..., min_length=1, max_length=100), page: int = Query(1, ge=1, le=500), user_id: str = Depends(get_current_user)):
#     return await forward_get("/search", {"query": query, "page": page}, user_id)


@router.get("/search")
async def search(query: str = Query(..., min_length=1, max_length=100), page: int = Query(1, ge=1, le=500)):
    return await forward_get("/search", {"query": query, "page": page})


