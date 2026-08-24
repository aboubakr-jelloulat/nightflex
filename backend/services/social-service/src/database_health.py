import time
from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from src.infrastructure.connection import get_async_session, async_engine

router = APIRouter(tags=["Health"])


@router.get("/health/db")
async def database_health(response: Response, session: AsyncSession = Depends(get_async_session)):
    """Database connectivity and diagnostics check"""
    start = time.perf_counter()

    try:
        result = await session.execute(
            text(
                "SELECT version(), current_database(), current_user, "
                "inet_server_addr()::text, inet_server_port()"
            )
        )

        version, db_name, db_user, server_addr, server_port = result.one()

        latency_ms = round((time.perf_counter() - start) * 1000, 2)
        
        pool = async_engine.pool

        return {
            "status": "healthy",
            "database": {
                "connected": True,
                "name": db_name,
                "user": db_user,
                "server": f"{server_addr}:{server_port}",
                "version": version.split(",")[0], 
            },
            "latency_ms": latency_ms,
            "pool": {
                "size": pool.size(),
                "checked_in": pool.checkedin(),
                "checked_out": pool.checkedout(),
                "overflow": pool.overflow(),
            },
        }

    except Exception as e:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {
            "status": "unhealthy",
            "database": {"connected": False},
            "error": str(e),
            "latency_ms": round((time.perf_counter() - start) * 1000, 2),
        }
