from src.app.auth.auth import active_authentication
from src.app.profile.deletion_state import has_active_deletion
from uuid import UUID

import jwt
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.infra.database import get_db
from src.core.auth.access_tokens import decode_access_token, decode_stream_token
from src.core.auth import session_cookie
from src.models.profile.user import User

router = APIRouter(prefix="/internal", tags=["internal"])

bearer_scheme = HTTPBearer(auto_error=False)

ALL_METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]


async def validate_claims(session: AsyncSession, claims: dict) -> User:
    try:
        user_id = UUID(claims["sub"])
    except (KeyError, ValueError):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid token subject")
    result = await session.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid or expired session")
    if not await active_authentication(session, user, claims):
        raise HTTPException(401, "Please sign in again.")
    deleting = await has_active_deletion(session, user_id)
    if deleting:
        raise HTTPException(403, "Account deletion is in progress.")
    return user


async def validate_access_token(session: AsyncSession, token: str) -> tuple[User, dict]:
    try:
        claims = decode_access_token(token)
    except jwt.PyJWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid or expired access token")
    return await validate_claims(session, claims), claims


@router.api_route("/validate", methods=ALL_METHODS)
async def validate_internal(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme), session: AsyncSession = Depends(get_db)
) -> Response:
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="missing authorization header")
    user, _ = await validate_access_token(session, credentials.credentials)
    return Response(status_code=status.HTTP_200_OK, headers={"X-User-Id": str(user.id), "X-Username": user.username})


@router.api_route("/stream/validate", methods=ALL_METHODS)
async def validate_stream_internal(request: Request, session: AsyncSession = Depends(get_db)) -> Response:
    token = request.cookies.get(session_cookie.STREAM_COOKIE)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="missing stream session")
    try:
        claims = decode_stream_token(token)
    except jwt.PyJWTError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="invalid or expired stream session")
    user = await validate_claims(session, claims)
    return Response(status_code=status.HTTP_200_OK, headers={"X-User-Id": str(user.id), "X-Username": user.username})
