import os
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
import httpx
from middleware.auth import get_current_user
from dotenv import load_dotenv


load_dotenv()

router = APIRouter(prefix="/api/social", tags=["Social"])

_http_client: Optional[httpx.AsyncClient] = None

def get_http_client():
    if _http_client is None:
        raise HTTPException(status_code=503, detail="Social service not initialized")
    return _http_client

@asynccontextmanager
async def social_lifespan(app):
    global _http_client

    base_url = os.getenv("SOCIAL_SERVICE_URL")
    if not base_url:
        raise RuntimeError("SOCIAL_SERVICE_URL is not set")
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
        response = await client.get(path, params=params, headers=headers)
    except httpx.HTTPError as exc:
        raise _translate_httpx_error(exc) from exc
    if response.status_code != 200:
        raise HTTPException(status_code=502, detail=f"Social request failed: {response.status_code} {response.text}")

    try:
        return response.json()
    except ValueError:
        raise HTTPException(status_code=502, detail="Invalid response from social service")


async def forward_post(path: str, json: dict, user_id: str | None = None) -> dict:
    headers = {"X-User-Id": str(user_id)} if user_id else {}

    client = get_http_client()
    try:
        response = await client.post(path, json=json, headers=headers)
    except httpx.HTTPError as exc:
        raise _translate_httpx_error(exc) from exc
    if response.status_code not in (200, 201):
        raise HTTPException(status_code=502, detail=f"Social request failed: {response.status_code} {response.text}")

    try:
        return response.json()
    except ValueError:
        raise HTTPException(status_code=502, detail="Invalid response from social service")


async def forward_patch(path: str, json: dict, user_id: str | None = None) -> dict:
    headers = {"X-User-Id": str(user_id)} if user_id else {}

    client = get_http_client()
    try:
        response = await client.patch(path, json=json, headers=headers)
    except httpx.HTTPError as exc:
        raise _translate_httpx_error(exc) from exc
    if response.status_code != 200:
        raise HTTPException(status_code=502, detail=f"Social request failed: {response.status_code} {response.text}")

    try:
        return response.json()
    except ValueError:
        raise HTTPException(status_code=502, detail="Invalid response from social service")


async def forward_delete(path: str, user_id: str | None = None) -> dict:
    headers = {"X-User-Id": str(user_id)} if user_id else {}

    client = get_http_client()
    try:
        response = await client.delete(path, headers=headers)
    except httpx.HTTPError as exc:
        raise _translate_httpx_error(exc) from exc
    if response.status_code != 200:
        raise HTTPException(status_code=502, detail=f"Social request failed: {response.status_code} {response.text}")

    try:
        return response.json()
    except ValueError:
        raise HTTPException(status_code=502, detail="Invalid response from social service")


def _translate_httpx_error(exc: httpx.HTTPError) -> HTTPException:
    if isinstance(exc, httpx.TimeoutException):
        return HTTPException(status_code=504, detail="Social service timed out")
    elif isinstance(exc, httpx.ConnectError):
        return HTTPException(status_code=503, detail="Social service unavailable")
    else:
        return HTTPException(status_code=502, detail="Social service request failed")


# ── Comments ──────────────────────────────────────────────────────────────────


@router.post("/comments", status_code=201)
async def create_comment(data: dict):
    return await forward_post("/comments/", data)


@router.get("/comments/movie/{movie_id}")
async def get_movie_comments(movie_id: str, offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100)):
    return await forward_get(f"/comments/movie/{movie_id}", {"offset": offset, "limit": limit})


@router.get("/comments/user/{user_id}")
async def get_user_comments(user_id: str, offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100)):
    return await forward_get(f"/comments/user/{user_id}", {"offset": offset, "limit": limit})


@router.get("/comments/{comment_id}")
async def get_comment(comment_id: str):
    return await forward_get(f"/comments/{comment_id}", {})


@router.patch("/comments/{comment_id}")
async def update_comment(comment_id: str, data: dict):
    return await forward_patch(f"/comments/{comment_id}", data)


@router.delete("/comments/{comment_id}")
async def delete_comment(comment_id: str):
    return await forward_delete(f"/comments/{comment_id}")


# ── Watch History ─────────────────────────────────────────────────────────────


@router.post("/watch-history", status_code=201)
async def create_watch_history(data: dict):
    return await forward_post("/watch-history/", data)


@router.get("/watch-history/user/{user_id}")
async def get_user_watch_history(user_id: str, offset: int = Query(0, ge=0), limit: int = Query(20, ge=1, le=100)):
    return await forward_get(f"/watch-history/user/{user_id}", {"offset": offset, "limit": limit})


@router.get("/watch-history/user/{user_id}/movie/{movie_id}")
async def get_user_movie_progress(user_id: str, movie_id: str):
    return await forward_get(f"/watch-history/user/{user_id}/movie/{movie_id}", {})


@router.get("/watch-history/{watch_history_id}")
async def get_watch_history(watch_history_id: str):
    return await forward_get(f"/watch-history/{watch_history_id}", {})


@router.patch("/watch-history/{watch_history_id}")
async def update_watch_history(watch_history_id: str, data: dict):
    return await forward_patch(f"/watch-history/{watch_history_id}", data)


@router.delete("/watch-history/{watch_history_id}")
async def delete_watch_history(watch_history_id: str):
    return await forward_delete(f"/watch-history/{watch_history_id}")