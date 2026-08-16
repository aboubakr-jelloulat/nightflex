# import sqlalchemy toolkit and the app settings
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from src.core.config import settings

# the single connection pool to Postgres via asyncpg
engine = create_async_engine(settings.DATABASE_URL, echo=False) 

# session factory
AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)

# FastAPI dependency
async def get_db():
    async with AsyncSessionLocal() as session:
        yield session