"""A stopped production worker must not create paid provider calls."""

import uuid
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from pydantic import SecretStr

from app.authz import Principal
from app.config import settings
from app.routers import voice


async def test_missing_worker_refuses_before_database_or_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "app_env", "production")
    monkeypatch.setattr(settings, "openai_api_key", SecretStr("test-key-not-a-real-provider-key"))
    provider = AsyncMock()
    monkeypatch.setattr(voice, "place_call", provider)
    redis = AsyncMock()
    redis.exists.return_value = False
    db = AsyncMock()
    principal = Principal("student", None, uuid.uuid4(), uuid.uuid4(), "readiness-test")
    body = voice.VoiceSessionBody(
        sdp="v=0\r\no=test-offer", purpose="student_lesson", locale="en-IN", lesson_id="test-lesson"
    )
    with pytest.raises(HTTPException) as exc:
        await voice.create_voice_session(body, principal, db, redis)
    assert exc.value.status_code == 503
    assert exc.value.detail["error"] == "voice_worker_unavailable"
    provider.assert_not_awaited()
    db.execute.assert_not_awaited()
