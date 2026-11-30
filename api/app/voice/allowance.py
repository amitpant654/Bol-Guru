"""Production voice starts: atomic weekly allowance and temporary start reservations."""

import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from redis.asyncio import Redis

from app.config import Settings

WEEKLY_SESSIONS = 3
START_TIMEOUT_S = 180  # longer than the bounded provider retry budget

RESERVE = """
if not redis.call('SET', KEYS[3], ARGV[1], 'NX', 'EX', ARGV[5]) then return -2 end
redis.call('ZREMRANGEBYSCORE', KEYS[2], '-inf', ARGV[2])
local charged = redis.call('SISMEMBER', KEYS[1], ARGV[3]) == 1
    or redis.call('EXISTS', KEYS[4]) == 1
if not charged then
    if redis.call('SCARD', KEYS[1]) + redis.call('ZCARD', KEYS[2]) >= tonumber(ARGV[6]) then
        redis.call('DEL', KEYS[3])
        return -1
    end
    redis.call('ZADD', KEYS[2], tonumber(ARGV[2]) + tonumber(ARGV[5]), ARGV[3])
    redis.call('EXPIREAT', KEYS[2], ARGV[4])
end
if charged then return 0 else return 1 end
"""

FINISH = """
if redis.call('GET', KEYS[3]) ~= ARGV[1] then return 0 end
redis.call('ZREM', KEYS[2], ARGV[2])
if ARGV[4] == '1' then
    redis.call('SADD', KEYS[1], ARGV[2])
    redis.call('EXPIREAT', KEYS[1], ARGV[3])
end
if ARGV[5] == '1' then redis.call('SET', KEYS[4], '1', 'EX', 3600) end
redis.call('DEL', KEYS[3])
return 1
"""


def week_window(now: datetime, timezone: str) -> tuple[str, int]:
    local = now.astimezone(ZoneInfo(timezone))
    monday = (local - timedelta(days=local.weekday())).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return monday.date().isoformat(), int((monday + timedelta(days=7)).timestamp())


@asynccontextmanager
async def voice_allowance(
    redis: Redis, cfg: Settings, family_id: uuid.UUID, session_id: uuid.UUID
) -> AsyncIterator[None]:
    if not cfg.is_production:
        yield
        return
    week, expires = week_window(datetime.now(UTC), cfg.app_timezone)
    base = f"voice:allowance:{family_id}:{week}"
    keys = [
        f"{base}:charged",
        f"{base}:pending",
        f"voice:start:{session_id}",
        f"voice:charged-session:{session_id}",
    ]
    token = uuid.uuid4().hex
    result = int(
        await redis.eval(
            RESERVE,
            len(keys),
            *keys,
            token,
            int(time.time()),
            str(session_id),
            expires,
            START_TIMEOUT_S,
            WEEKLY_SESSIONS,
        )
    )
    if result == -2:
        raise HTTPException(
            409,
            {
                "error": "voice_start_in_progress",
                "message": "This voice session is already starting.",
            },
        )
    if result == -1:
        raise HTTPException(
            429,
            {
                "error": "weekly_voice_allowance_used",
                "message": (
                    "Your three voice sessions for this week are used. "
                    "Voice resets on Monday; text study is still available."
                ),
            },
        )
    success = False
    try:
        yield
        success = True
    finally:
        await redis.eval(
            FINISH,
            len(keys),
            *keys,
            token,
            str(session_id),
            expires,
            "1" if success and result == 1 else "0",
            "1" if success else "0",
        )
