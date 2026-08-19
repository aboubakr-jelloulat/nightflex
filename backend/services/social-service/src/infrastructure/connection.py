from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker as async_sessionmaker
from src.infrastructure.config import db_settings


# Base factory function to map Python classes to database tables
Base = declarative_base()

#  Sync Engine for migrations, scripts 
sync_engine = create_engine(
    db_settings.postgres_sync_connection_string,
    echo=True,
    pool_size=10,
    max_overflow=20,
)

SyncSessionLocal = sessionmaker(
    bind=sync_engine,
    autocommit=False,
    autoflush=False,
)

#  Async Engine for endpoints I/O
async_engine = create_async_engine(
    db_settings.postgres_connection_string,  
    echo=True,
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
    expire_on_commit=False,
)

#  DI 

def get_sync_session():
    """Get a sync session."""
    db = SyncSessionLocal()
    try:
        yield db
    finally:
        db.close()

async def get_async_session():
    """Get an async session."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()
