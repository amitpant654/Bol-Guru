"""BoloGuru worker process (ADR-0001, ADR-0006): a plain asyncio process that

- writes a heartbeat to Redis, which /api/health reports,
- owns the realtime sideband connections: one CallRunner per queued call (app/voice/sideband.py),
- schedules spaced revision for newly mastered objectives (ENG-07, app/tutor/revision.py).

Run: `python -m app.worker`. Container healthcheck: `python -m app.worker --health`.
"""

import asyncio
import logging
import signal
import sys
from datetime import UTC, datetime

from redis import Redis as SyncRedis
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.config import settings
from app.deps import SessionLocal
from app.health import WORKER_HEARTBEAT_KEY
from app.logs import configure_logging
from app.tutor import revision
from app.voice.sideband import attach_loop

HEARTBEAT_INTERVAL_S = 10
HEARTBEAT_TTL_S = 30
REVISION_INTERVAL_S = 60
REVISION_LOCK = "job:revision"
log = logging.getLogger("app.worker")


async def beat(redis: Redis) -> None:
    await redis.set(WORKER_HEARTBEAT_KEY, datetime.now(UTC).isoformat(), ex=HEARTBEAT_TTL_S)


async def heartbeat(redis: Redis, stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            await beat(redis)
        except Exception:  # noqa: S110  # keep running; health shows the missing heartbeat
            pass
        try:
            await asyncio.wait_for(stop.wait(), HEARTBEAT_INTERVAL_S)
        except TimeoutError:
            pass


async def revision_once(redis: Redis, sessions: async_sessionmaker[AsyncSession]) -> int | None:
    """One run of the ENG-07 job, guarded by a Redis lock so only one worker runs it.
    Returns how many schedules it created, or None if another worker holds the lock."""
    if not await redis.set(REVISION_LOCK, "1", nx=True, px=REVISION_INTERVAL_S * 1000 - 5000):
        return None
    async with sessions() as db:
        return await revision.schedule_new(db)


async def revision_loop(
    redis: Redis, sessions: async_sessionmaker[AsyncSession], stop: asyncio.Event
) -> None:
    while not stop.is_set():
        try:
            created = await revision_once(redis, sessions)
            if created:
                log.info("revision scheduled", extra={"outcome": f"created {created}"})
        except Exception as exc:  # keep the worker alive; the next run retries
            log.warning("revision job failed", extra={"error": type(exc).__name__})
        try:
            await asyncio.wait_for(stop.wait(), REVISION_INTERVAL_S)
        except TimeoutError:
            pass


async def amain() -> None:
    redis = Redis.from_url(settings.redis_url)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)
    try:
        await asyncio.gather(
            heartbeat(redis, stop),
            attach_loop(settings, redis, SessionLocal, stop),
            revision_loop(redis, SessionLocal, stop),
        )
    finally:
        await redis.aclose()


def healthy() -> bool:
    try:
        client = SyncRedis.from_url(settings.redis_url, socket_timeout=2)
        return bool(client.exists(WORKER_HEARTBEAT_KEY))
    except Exception:
        return False


def main() -> None:
    if "--health" in sys.argv:
        sys.exit(0 if healthy() else 1)
    configure_logging(settings.log_level)
    asyncio.run(amain())


if __name__ == "__main__":
    main()
