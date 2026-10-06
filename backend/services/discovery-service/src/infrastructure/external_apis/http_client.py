"""Shared HTTP client for external movie providers."""

import json
import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)

_TIMEOUT = httpx.Timeout(connect=3.0, read=10.0, write=5.0, pool=2.0)
_LIMITS = httpx.Limits(max_connections=20, max_keepalive_connections=10)
_client: httpx.AsyncClient | None = None


def _new_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=_TIMEOUT,
        limits=_LIMITS,
        follow_redirects=False,
        trust_env=False,
    )


async def init_http_client() -> None:
    global _client
    if _client is None:
        _client = _new_client()


async def close_http_client() -> None:
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None


def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = _new_client()
    return _client


# * = everything after the first positional argument must be passed as a keyword argument
async def get_json(url: str, *,
    params: dict[str, Any] | None = None, headers: dict[str, str] | None = None ) -> dict[str, Any] | list[Any]:
    try:
        response = await _get_client().get(url, params=params, headers=headers)
        response.raise_for_status()
                
        if len(response.content) > 1_048_576: # reject responses larger than 1 MB to prevent DoS
            raise ValueError("provider response too large")

        return response.json()
    except (httpx.HTTPError, ValueError) as exc:
        logger.warning("Provider request failed: %s", type(exc).__name__)
        raise
