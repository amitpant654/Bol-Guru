"""Integration test against the real redis service (compose profile `test`)."""

import asyncio
import os

from redis.asyncio import Redis

from worker.main import HEARTBEAT_KEY, HEARTBEAT_TTL_S, run


async def test_run_writes_heartbeat_with_ttl_and_stops_on_signal() -> None:
    redis = Redis.from_url(os.environ["REDIS_URL"])
    await redis.delete(HEARTBEAT_KEY)
    stop = asyncio.Event()
    task = asyncio.create_task(run(redis, stop))
    for _ in range(50):
        if await redis.exists(HEARTBEAT_KEY):
            break
        await asyncio.sleep(0.05)
    stop.set()
    await asyncio.wait_for(task, 2)  # stops promptly, not after the full interval
    ttl = await redis.ttl(HEARTBEAT_KEY)
    assert 0 < ttl <= HEARTBEAT_TTL_S
    await redis.delete(HEARTBEAT_KEY)
    await redis.aclose()
