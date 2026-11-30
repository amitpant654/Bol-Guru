"""Prevent duplicate production voice starts without limiting weekly usage."""

import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import HTTPException
from redis.asyncio import Redis

from app.config import Settings

START_TIMEOUT_S = 180  # longer than the bounded provider retry budget

RELEASE = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
    return redis.call('DEL', KEYS[1])
end
return 0
"""


@asynccontextmanager
async def voice_start_reservation(
    redis: Redis, cfg: Settings, session_id: uuid.UUID
) -> AsyncIterator[None]:
    if not cfg.is_production:
        yield
        return
    key = f"voice:start:{session_id}"
    token = uuid.uuid4().hex
    if not await redis.set(key, token, nx=True, ex=START_TIMEOUT_S):
        raise HTTPException(
            409,
            {
                "error": "voice_start_in_progress",
                "message": "This voice session is already starting.",
            },
        )
    try:
        yield
    finally:
        # A timed-out start must not release a newer request's reservation.
        await redis.eval(RELEASE, 1, key, token)
