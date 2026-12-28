from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase
from app.core.config import get_settings

settings = get_settings()

# The async engine uses asyncpg under the hood — non-blocking DB calls
# so FastAPI can handle other requests while waiting on Postgres
engine = create_async_engine(
    settings.database_url,
    echo=settings.debug,  # logs all SQL in debug mode
    pool_size=10,
    max_overflow=20,
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,  # keep objects usable after commit without re-querying
)


class Base(DeclarativeBase):
    """Base class all SQLAlchemy models inherit from."""
    pass


async def get_db() -> AsyncSession:
    """FastAPI dependency — injects a DB session into route handlers."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
