import os
from uuid import UUID

import httpx
from fastapi import HTTPException, Request, status


class CurrentUser:
    def __init__(self, user_id: UUID, username: str):
        self.user_id = user_id
        self.username = username


AUTH_SERVICE_URL = os.getenv("AUTH_SERVICE_URL", "http://auth-service:8000").rstrip("/")
AUTH_TIMEOUT = httpx.Timeout(connect=2.0, read=5.0, write=2.0, pool=2.0)


async def get_current_user(request: Request) -> CurrentUser:
    """Validate the bearer session instead of trusting proxy identity headers."""

    authorization = request.headers.get("Authorization", "")
    if not authorization.startswith("Bearer ") or not authorization.removeprefix("Bearer ").strip():
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="unauthenticated")

    try:
        async with httpx.AsyncClient(timeout=AUTH_TIMEOUT, trust_env=False) as client:
            response = await client.post(f"{AUTH_SERVICE_URL}/internal/validate", headers={"Authorization": authorization})

    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="authentication service unavailable") from exc

    if response.status_code == status.HTTP_403_FORBIDDEN:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="authentication rejected")
    if response.status_code != status.HTTP_200_OK:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="unauthenticated")

    user_id = response.headers.get("X-User-Id")
    username = response.headers.get("X-Username", "")
    
    try:
        return CurrentUser(UUID(user_id) if user_id else None, username)
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="invalid authentication response") from exc
