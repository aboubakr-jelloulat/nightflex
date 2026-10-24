from uuid import UUID
from fastapi import Header, HTTPException, status


class CurrentUser:
    def __init__(self, user_id: UUID):
        self.user_id = user_id


async def get_current_user(
    x_user_id: str | None = Header(default=None, alias="X-User-Id")) -> CurrentUser:
    """Accept the identity injected by Traefik ForwardAuth."""
    if not x_user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="unauthenticated")
    try:
        return CurrentUser(UUID(x_user_id))
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid user id")
