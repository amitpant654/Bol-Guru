"""Voice starts have no weekly cap; duplicate pending starts remain protected."""

import asyncio
import uuid
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException

from app.config import Settings
from app.voice.allowance import RELEASE, START_TIMEOUT_S, voice_start_reservation

pytestmark = pytest.mark.asyncio
CFG = Settings().model_copy(update={"app_env": "production"})


async def test_more_than_three_successful_sessions_are_allowed() -> None:
    redis = AsyncMock()
    redis.set.return_value = True
    for _ in range(20):
        async with voice_start_reservation(redis, CFG, uuid.uuid4()):
            pass
    assert redis.set.await_count == 20 and redis.eval.await_count == 20
    assert all(c.args[0].startswith("voice:start:") for c in redis.set.await_args_list)
    # Old weekly allowance counters are never read or updated.
    redis.scard.assert_not_awaited()
    redis.sadd.assert_not_awaited()


async def test_failed_start_releases_reservation_and_can_retry() -> None:
    redis = AsyncMock()
    redis.set.return_value = True
    session = uuid.uuid4()
    with pytest.raises(RuntimeError, match="provider failed"):
        async with voice_start_reservation(redis, CFG, session):
            raise RuntimeError("provider failed")
    async with voice_start_reservation(redis, CFG, session):
        pass
    assert redis.eval.await_count == 2
    for acquired, released in zip(
        redis.set.await_args_list, redis.eval.await_args_list, strict=True
    ):
        assert acquired.kwargs == {"nx": True, "ex": START_TIMEOUT_S}
        assert released.args == (RELEASE, 1, acquired.args[0], acquired.args[1])
    assert redis.set.await_args_list[0].args[1] != redis.set.await_args_list[1].args[1]


async def test_duplicate_pending_start_is_rejected_without_releasing_owner() -> None:
    redis = AsyncMock()
    redis.set.side_effect = [True, None]
    session = uuid.uuid4()
    async with voice_start_reservation(redis, CFG, session):
        with pytest.raises(HTTPException) as exc:
            async with voice_start_reservation(redis, CFG, session):
                pytest.fail("duplicate start was allowed")
        assert exc.value.status_code == 409
        assert exc.value.detail["error"] == "voice_start_in_progress"
        redis.eval.assert_not_awaited()
    redis.eval.assert_awaited_once()


async def test_concurrent_distinct_sessions_have_no_weekly_limit() -> None:
    redis = AsyncMock()
    redis.set.return_value = True

    async def start() -> None:
        async with voice_start_reservation(redis, CFG, uuid.uuid4()):
            await asyncio.sleep(0)

    await asyncio.gather(*(start() for _ in range(20)))
    assert redis.set.await_count == 20 and redis.eval.await_count == 20


async def test_development_starts_do_not_require_redis() -> None:
    redis = AsyncMock()
    async with voice_start_reservation(redis, Settings(), uuid.uuid4()):
        pass
    redis.set.assert_not_awaited()
    redis.eval.assert_not_awaited()
