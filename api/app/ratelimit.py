"""SAFE-04 rate limits: Redis fixed windows (ADR-0011).

Limits key on the account (user id, student id or email), never the client IP: behind the
Next.js proxy every request comes from the web container, and a client-sent X-Forwarded-For is
passed through unchanged, so it can't be trusted (docs/research/security.md §C).
"""

from collections.abc import Callable, Coroutine
from typing import Any

from fastapi import HTTPException, Request
from redis.asyncio import Redis

from app.authz import principal_from_request
from app.deps import redis_client


async def hit(redis: Redis, key: str, max_hits: int, window_s: int, message: str) -> None:
    count = await redis.incr(key)
    if count == 1:
        await redis.expire(key, window_s)
    if count > max_hits:
        raise HTTPException(429, {"error": "rate_limited", "message": message})


def throttle(
    name: str, max_hits: int, window_s: int = 60, anonymous: bool = False
) -> Callable[[Request], Coroutine[Any, Any, None]]:
    """Route dependency: at most `max_hits` requests per `window_s` per signed-in account.
    Anonymous requests are counted only when `anonymous` (one shared bucket, e.g. signup);
    otherwise they pass through to `require`, which answers 401 or serves a public route."""

    async def dependency(request: Request) -> None:
        p = principal_from_request(request)
        if p is None and not anonymous:
            return
        who = (p.user_id or p.student_id) if p else "anonymous"
        await hit(
            redis_client,
            f"rl:{name}:{who}",
            max_hits,
            window_s,
            "Too many requests. Please wait a minute and try again.",
        )

    return dependency
