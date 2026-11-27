"""The worker's heartbeat (read by /api/health) against the real Redis service."""

import asyncio

from app.deps import redis_client
from app.health import WORKER_HEARTBEAT_KEY
from app.worker import HEARTBEAT_TTL_S, heartbeat


async def test_heartbeat_has_ttl_and_stops_promptly() -> None:
    await redis_client.delete(WORKER_HEARTBEAT_KEY)
    stop = asyncio.Event()
    task = asyncio.create_task(heartbeat(redis_client, stop))
    for _ in range(50):
        if await redis_client.exists(WORKER_HEARTBEAT_KEY):
            break
        await asyncio.sleep(0.05)
    stop.set()
    await asyncio.wait_for(task, 2)  # stops promptly, not after the full interval
    ttl = await redis_client.ttl(WORKER_HEARTBEAT_KEY)
    assert 0 < ttl <= HEARTBEAT_TTL_S
