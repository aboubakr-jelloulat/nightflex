from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from src.core.database import get_db
from src.core.config import settings
from src.core.two_factor import keys
from src.models.user import User
from src.core.email import login_email_available

router = APIRouter()


@router.get("/health")
async def health() -> dict:
    return {"status": "ok", "service": "auth-service"}


@router.get("/ready")
async def ready(session: AsyncSession = Depends(get_db)) -> dict:
    enabled = await session.scalar(select(User.id).where(User.is_2fa_enabled.is_(True)).limit(1))
    if settings.TWO_FACTOR_ENROLLMENT_ENABLED or enabled is not None:
        keys()
    email_user = await session.scalar(select(User.id).where(User.two_factor_method == "email").limit(1))
    if email_user is not None and not login_email_available():
        raise HTTPException(503, "Email verification delivery is not configured.")
    return {"status": "ready", "service": "auth-service"}
