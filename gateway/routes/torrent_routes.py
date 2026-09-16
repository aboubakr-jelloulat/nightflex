import os
from contextlib import asynccontextmanager
from typing import Optional

import httpx
from dotenv import load_dotenv
from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from starlette.background import BackgroundTask

load_dotenv()

router = APIRouter(prefix="/api/torrents", tags=["Torrent"])

_http_client: Optional[httpx.AsyncClient] = None


def get_http_client() -> httpx.AsyncClient:
    if _http_client is None:
        raise HTTPException(status_code=503, detail="Torrent service not initialized")
    return _http_client



@asynccontextmanager
async def torrent_lifespan(app: FastAPI):
    global _http_client

    base_url = os.getenv("TORRENT_SERVICE_URL")
    if not base_url:
        raise RuntimeError("TORRENT_SERVICE_URL is not set")
    base_url = base_url.rstrip("/")

    _http_client = httpx.AsyncClient(
        base_url=base_url,
        # /watch may wait while the torrent becomes streamable, so the gateway
        # client needs the same long read window as the streaming endpoint.
        timeout=httpx.Timeout(connect=3.0, read=310.0, write=10.0, pool=3.0),
    )
    try:
        yield
    finally:
        await _http_client.aclose()
        _http_client = None

def _translate_httpx_error(exc: httpx.HTTPError) -> HTTPException:
    if isinstance(exc, httpx.TimeoutException):
        return HTTPException(status_code=504, detail="Torrent service timed out")
    if isinstance(exc, httpx.RequestError):
        return HTTPException(status_code=503, detail="Torrent service unavailable")
    return HTTPException(status_code=502, detail="Torrent request failed")


def _parse_json_or_502(response: httpx.Response) -> dict:
    if response.status_code != 200:
        raise HTTPException(status_code=502, detail=f"Torrent request failed (upstream {response.status_code})")
    try:
        return response.json()
    except ValueError:
        raise HTTPException(status_code=502, detail="Invalid response from torrent service")



@router.post("/start")
async def start_torrent(payload: dict) -> dict:
    client = get_http_client()
    try:
        response = await client.post("/api/v1/stream/start", json=payload)
    except httpx.HTTPError as exc:
        raise _translate_httpx_error(exc) from exc
    return _parse_json_or_502(response)


@router.get("/watch/{job_id}")
async def watch_torrent(job_id: str, request: Request):
    client = get_http_client()
    try:
        upstream_headers = {}
        if range_header := request.headers.get("range"):
            upstream_headers["Range"] = range_header
        upstream_request = client.build_request(
            "GET",
            f"/api/v1/stream/watch/{job_id}",
            headers=upstream_headers,
        )
        response = await client.send(
            upstream_request,
            stream=True,
        )
    except httpx.HTTPError as exc:
        raise _translate_httpx_error(exc) from exc

    if response.status_code not in (200, 206):
        await response.aclose()
        raise HTTPException(status_code=502, detail="Stream request failed")

    headers = {
        name: value
        for name, value in response.headers.items()
        if name.lower() in {"accept-ranges", "cache-control", "content-length", "content-range"}
    }
    return StreamingResponse(
        response.aiter_raw(),
        status_code=response.status_code,
        media_type=response.headers.get("content-type", "video/mp4"),
        headers=headers,
        background=BackgroundTask(response.aclose),
    )
