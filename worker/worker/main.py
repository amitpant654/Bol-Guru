"""BoloGuru worker process.

Phase 0 skeleton: it proves liveness by writing a heartbeat to Redis, which the API's
/api/health reports. Realtime sideband connections and scheduled jobs arrive in later
phases (see docs/decisions/0001-stack-and-worker.md).
"""

import asyncio
import json
import logging
import os
import signal
from datetime import UTC, datetime

from redis.asyncio import Redis

# Read by the API (api/app/health.py); keep the key name in sync.
HEARTBEAT_KEY = "worker:heartbeat"
HEARTBEAT_INTERVAL_S = 10
HEARTBEAT_TTL_S = 30

log = logging.getLogger("worker")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        return json.dumps(
            {
                "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
                "level": record.levelname.lower(),
                "logger": record.name,
                "msg": record.getMessage(),
            }
        )


async def beat(redis: Redis) -> None:
    await redis.set(HEARTBEAT_KEY, datetime.now(UTC).isoformat(), ex=HEARTBEAT_TTL_S)


async def run(redis: Redis, stop: asyncio.Event) -> None:
    log.info("worker started")
    while not stop.is_set():
        try:
            await beat(redis)
        except Exception as exc:  # keep running; health shows the missing heartbeat
            log.warning("heartbeat failed: %s", type(exc).__name__)
        try:
            await asyncio.wait_for(stop.wait(), HEARTBEAT_INTERVAL_S)
        except TimeoutError:
            pass
    log.info("worker stopping")


async def amain() -> None:
    redis = Redis.from_url(os.environ.get("REDIS_URL", "redis://redis:6379/0"))
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)
    try:
        await run(redis, stop)
    finally:
        await redis.aclose()


def main() -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "info").upper(), handlers=[handler])
    asyncio.run(amain())


if __name__ == "__main__":
    main()
