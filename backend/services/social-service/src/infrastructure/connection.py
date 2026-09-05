from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker as async_sessionmaker
from src.infrastructure.config import db_settings


# Base factory function to map Python classes to database tables.
#  if any class inherits from it here will be mapped to a table in the database.
Base = declarative_base()



#  Async Engine for endpoints I/O
async_engine = create_async_engine(
    db_settings.postgres_connection_string,
    pool_size=10,
    max_overflow=20,
    pool_pre_ping=True,
    pool_recycle=60 ** 2,  # 1h
)

AsyncSessionLocal = async_sessionmaker(
    bind=async_engine,
    class_=AsyncSession,
    autocommit=False,
    autoflush=False,
)

#  DI 


async def get_async_session():
    """Get an async session."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()
