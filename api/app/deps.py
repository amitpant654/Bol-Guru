from collections.abc import AsyncIterator

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.config import settings

# Both clients connect lazily, so importing this module never touches the network.
engine: AsyncEngine = create_async_engine(
    settings.database_url,
    pool_pre_ping=True,
    # Hosted instances must release clients instead of each holding an idle pool
    # against the shared Supabase connection limit. Local Compose keeps pooling.
    **({"poolclass": NullPool} if settings.is_production else {}),
)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)
redis_client: Redis = Redis.from_url(settings.redis_url)


def get_engine() -> AsyncEngine:
    return engine


def get_redis() -> Redis:
    return redis_client


async def get_db() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session
