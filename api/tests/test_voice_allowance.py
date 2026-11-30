"""Exercise allowance reservations against real Redis, without provider calls."""

import asyncio
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime

import pytest
from fastapi import HTTPException
from redis.asyncio import Redis

from app.config import Settings, settings
from app.voice.allowance import voice_allowance, week_window

type AllowanceEnv = tuple[Redis, Settings, uuid.UUID, list[uuid.UUID]]


@pytest.fixture
async def allowance_env() -> AsyncIterator[AllowanceEnv]:
    redis = Redis.from_url(settings.redis_url)
    cfg = settings.model_copy(update={"app_env": "production", "app_timezone": "Asia/Kolkata"})
    family = uuid.uuid4()
    sessions = [uuid.uuid4() for _ in range(20)]
    try:
        yield redis, cfg, family, sessions
    finally:
        keys = [key async for key in redis.scan_iter(match=f"voice:allowance:{family}:*")]
        keys += [f"voice:start:{s}" for s in sessions]
        keys += [f"voice:charged-session:{s}" for s in sessions]
        await redis.delete(*keys)
        await redis.aclose()


def test_week_resets_at_monday_in_india() -> None:
    sunday = datetime(2026, 11, 29, 18, 29, tzinfo=UTC)
    monday = datetime(2026, 11, 29, 18, 30, tzinfo=UTC)
    assert week_window(sunday, "Asia/Kolkata") == ("2026-11-23", int(monday.timestamp()))
    assert week_window(monday, "Asia/Kolkata")[0] == "2026-11-30"


async def test_failed_starts_do_not_consume_allowance(allowance_env: AllowanceEnv) -> None:
    redis, cfg, family, sessions = allowance_env
    for session in sessions[:3]:
        with pytest.raises(RuntimeError):
            async with voice_allowance(redis, cfg, family, session):
                raise RuntimeError("failed provider start")
    for session in sessions[:3]:
        async with voice_allowance(redis, cfg, family, session):
            pass
    with pytest.raises(HTTPException) as exc:
        async with voice_allowance(redis, cfg, family, sessions[3]):
            pass
    assert exc.value.status_code == 429


async def test_reconnecting_same_lesson_does_not_count_again(allowance_env: AllowanceEnv) -> None:
    redis, cfg, family, sessions = allowance_env
    for _ in range(5):
        async with voice_allowance(redis, cfg, family, sessions[0]):
            pass
    for session in sessions[1:3]:
        async with voice_allowance(redis, cfg, family, session):
            pass
    with pytest.raises(HTTPException):
        async with voice_allowance(redis, cfg, family, sessions[3]):
            pass


async def test_concurrent_starts_cannot_exceed_three(allowance_env: AllowanceEnv) -> None:
    redis, cfg, family, sessions = allowance_env

    async def start(session: uuid.UUID) -> bool:
        try:
            async with voice_allowance(redis, cfg, family, session):
                await asyncio.sleep(0.03)
            return True
        except HTTPException as exc:
            assert exc.status_code == 429
            return False

    assert sum(await asyncio.gather(*(start(s) for s in sessions))) == 3


async def test_duplicate_pending_start_is_rejected(allowance_env: AllowanceEnv) -> None:
    redis, cfg, family, sessions = allowance_env
    async with voice_allowance(redis, cfg, family, sessions[0]):
        with pytest.raises(HTTPException) as exc:
            async with voice_allowance(redis, cfg, family, sessions[0]):
                pass
        assert exc.value.status_code == 409
    async with voice_allowance(redis, cfg, family, sessions[0]):
        pass
