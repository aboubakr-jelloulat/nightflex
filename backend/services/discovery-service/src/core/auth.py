from uuid import UUID
from fastapi import Header, HTTPException, status


class CurrentUser:
    def __init__(self, user_id: UUID, username: str):
        self.user_id = user_id
        self.username = username


async def get_current_user(
    x_user_id: str | None = Header(default=None, alias="X-User-Id"),
    x_username: str | None = Header(default=None, alias="X-Username"),
) -> CurrentUser:
    if not x_user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="unauthenticated",
        )
    try:
        return CurrentUser(UUID(x_user_id), x_username or "")
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid user id",
        )
