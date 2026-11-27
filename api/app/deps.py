from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.config import settings

# Both clients connect lazily, so importing this module never touches the network.
engine: AsyncEngine = create_async_engine(settings.database_url, pool_pre_ping=True)
redis_client: Redis = Redis.from_url(settings.redis_url)


def get_engine() -> AsyncEngine:
    return engine


def get_redis() -> Redis:
    return redis_client
