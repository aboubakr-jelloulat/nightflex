from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from src.core.infra.database import get_db
from src.core.two_factor.crypto import keys
from src.core.infra.mailer import email_available

router = APIRouter()


@router.get("/health")
async def health() -> dict:
    return {"status": "ok", "service": "auth-service"}


@router.get("/ready")
async def ready(session: AsyncSession = Depends(get_db)) -> dict:
    # Fresh registration always needs code encryption and email, even with no 2FA users.
    await session.execute(select(1))
    keys()
    if not email_available():
        raise HTTPException(503, "Email verification delivery is not configured.")
    return {"status": "ready", "service": "auth-service"}
