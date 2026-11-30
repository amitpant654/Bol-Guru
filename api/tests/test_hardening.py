"""Phase 7 hardening (ADR-0011): DEP-04 refusals, SAFE-02 retention, token revocation,
SAFE-04 rate and size limits, PII-free logs, and the parent session cap."""

import asyncio
import json
import logging
import os
import subprocess
import sys
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from functools import partial

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import select

from app import retention
from app.config import DEV_SECRET, settings, unsafe_config
from app.deps import SessionLocal, redis_client
from app.logs import JsonFormatter
from app.models import Attempt, AuditLog, DoubtGap, ParentSession
from app.voice import realtime
from app.voice.sideband import ParentCallRunner
from app.worker import RETENTION_LOCK, retention_once
from tests.conftest import (
    CHILD_PASSWORD,
    PASSWORD,
    NewClient,
    child_signs_in,
    csrf,
    signup_guardian,
)
from tests.fake_realtime import FakeRealtime, load
from tests.roles import as_guardian
from tests.test_parent_voice import parent_call
from tests.test_report import attempt, lesson_session, questions
from tests.test_sideband import cfg

GOOD_SECRET = "x" * 40


# ---------------------------------------------------------------- DEP-04


def prod(**over: object) -> list[str]:
    base = {
        "app_env": "production",
        "secret_key": SecretStr(GOOD_SECRET),
        "content_serve_mode": "approved_only",
        "seed_demo_data": False,
        "public_demo_access": False,
    }
    return unsafe_config(settings.model_copy(update={**base, **over}))


def test_production_refuses_unsafe_settings() -> None:
    assert prod() == []
    assert any("SECRET_KEY" in p for p in prod(secret_key=SecretStr(DEV_SECRET)))
    assert any("SECRET_KEY" in p for p in prod(secret_key=SecretStr("short")))
    assert any("allow_drafts" in p for p in prod(content_serve_mode="allow_drafts"))
    assert any("SEED_DEMO_DATA" in p for p in prod(seed_demo_data=True))
    assert any("STORE_RAW_AUDIO" in p for p in prod(store_raw_audio=True))
    # Development keeps its convenient defaults, but raw audio is refused everywhere.
    dev = settings.model_copy(update={"app_env": "development"})
    assert unsafe_config(dev) == []
    assert unsafe_config(dev.model_copy(update={"store_raw_audio": True})) != []


@pytest.mark.parametrize("module", ["app.main", "app.worker", "app.seed"])
def test_every_service_refuses_to_start(module: str) -> None:
    env = {**os.environ, "APP_ENV": "production"}  # default secret, drafts and demo seed
    code = (
        "import app.main"
        if module == "app.main"
        else f"import sys; sys.argv=['x']; import {module} as m; m.main()"
    )
    r = subprocess.run(  # noqa: S603  # fixed test code, not input
        [sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=60
    )
    assert r.returncode != 0
    assert "Refusing to start (DEP-04)" in r.stderr


def test_production_api_hides_the_docs() -> None:
    env = {
        **os.environ,
        "APP_ENV": "production",
        "SECRET_KEY": GOOD_SECRET,
        "CONTENT_SERVE_MODE": "approved_only",
        "SEED_DEMO_DATA": "false",
    }
    code = "import app.main as m; print(m.app.docs_url, m.app.openapi_url)"
    r = subprocess.run(  # noqa: S603  # fixed test code, not input
        [sys.executable, "-c", code], env=env, capture_output=True, text=True, timeout=60
    )
    assert r.returncode == 0, r.stderr
    assert r.stdout.split() == ["None", "None"]


# ---------------------------------------------------------------- SAFE-02


async def test_retention_purges_words_but_keeps_verdicts(new_client: NewClient) -> None:
    _, cid = await as_guardian(new_client)
    sid = uuid.UUID(cid)
    q = (await questions("practice_question"))[0]
    now = datetime.now(UTC)
    sess = await lesson_session(sid, now - timedelta(days=40))
    old = await attempt(sid, sess, q, now - timedelta(days=31), "correct")
    edge = await attempt(sid, sess, q, now - timedelta(days=29, hours=23), "incorrect")
    async with SessionLocal() as db:
        for a in await db.scalars(select(Attempt).where(Attempt.student_id == sid)):
            a.answer_text = "my secret words"
            a.evidence = {"model_evidence": "child said my secret words", "criterion_met": True}
        db.add_all(
            [
                DoubtGap(
                    student_id=sid,
                    locale="en-IN",
                    question_text="old q",
                    created_at=now - timedelta(days=31),
                ),
                DoubtGap(
                    student_id=sid,
                    locale="en-IN",
                    question_text="new q",
                    created_at=now - timedelta(days=1),
                ),
            ]
        )
        await db.commit()
    async with SessionLocal() as db:
        counts = await retention.purge(db, 30, now)
    assert counts["attempts_purged"] >= 1 and counts["gaps_deleted"] >= 1
    async with SessionLocal() as db:
        o = await db.get(Attempt, old)
        e = await db.get(Attempt, edge)
        assert o is not None and e is not None
        assert o.answer_text is None and "model_evidence" not in o.evidence
        assert (o.verdict, o.evidence.get("criterion_met")) == ("correct", True)  # evidence kept
        assert e.answer_text == "my secret words"  # inside the window: kept
        gaps = list(
            await db.scalars(select(DoubtGap.question_text).where(DoubtGap.student_id == sid))
        )
        assert gaps == ["new q"]
        log = await db.scalar(
            select(AuditLog)
            .where(AuditLog.action == "retention.purged")
            .order_by(AuditLog.id.desc())
        )
        assert log is not None and "secret" not in json.dumps(log.details)  # counts only
    async with SessionLocal() as db:  # idempotent
        again = await retention.purge(db, 30, now)
    assert again == {"attempts_purged": 0, "gaps_deleted": 0}


async def test_worker_runs_retention_under_a_lock() -> None:
    await redis_client.delete(RETENTION_LOCK)
    first = await retention_once(redis_client, SessionLocal)
    assert first is not None
    assert await retention_once(redis_client, SessionLocal) is None  # another run holds the lock
    await redis_client.delete(RETENTION_LOCK)


# ---------------------------------------------------------------- tokens


async def test_logout_revokes_a_copied_cookie(new_client: NewClient) -> None:
    c = await new_client()
    await signup_guardian(c)
    stolen = await new_client()
    stolen.cookies.update(c.cookies)  # an attacker copied the cookies
    assert (await stolen.get("/api/auth/me")).status_code == 200
    assert (await c.post("/api/auth/logout", headers=csrf(c))).status_code == 204
    assert (await stolen.get("/api/auth/me")).status_code == 401
    assert (await stolen.get("/api/students")).status_code == 401


# ---------------------------------------------------------------- SAFE-04 limits


async def test_login_lockout_is_per_email_and_ignores_forwarded_for(new_client: NewClient) -> None:
    c = await new_client()
    email = await signup_guardian(c)
    for i in range(5):
        r = await c.post(
            "/api/auth/login",
            json={"email": email, "password": "wrong-password-x"},
            headers={"X-Forwarded-For": f"10.0.0.{i}"},  # spoofed IPs don't reset the count
        )
        assert r.status_code == 401
    r = await c.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 429


async def test_per_account_throttle_and_service_wide_signup_cap(new_client: NewClient) -> None:
    c, child = await as_guardian(new_client)
    me = (await c.get("/api/auth/me")).json()
    await redis_client.set(f"rl:students:{me['user_id']}", 120, ex=60)
    r = await c.get(f"/api/students/{child}")
    assert r.status_code == 429 and r.json()["detail"]["error"] == "rate_limited"
    other, other_child = await as_guardian(new_client)
    assert (await other.get(f"/api/students/{other_child}")).status_code == 200  # per account
    await redis_client.set("rl:signup:anonymous", 120, ex=60)
    r = await (await new_client()).post(
        "/api/auth/signup",
        json={"email": f"x-{uuid.uuid4().hex[:6]}@example.test", "password": PASSWORD},
    )
    assert r.status_code == 429
    await redis_client.delete("rl:signup:anonymous")


async def test_request_bodies_over_64_kb_are_refused(new_client: NewClient) -> None:
    c, child = await as_guardian(new_client)
    big = {"display_name": "x" * 70_000}
    r = await c.patch(f"/api/students/{child}", json=big, headers=csrf(c))
    assert r.status_code == 413

    async def chunks() -> AsyncIterator[bytes]:  # no Content-Length: counted as it streams
        yield b'{"display_name": "'
        for _ in range(80):
            yield b"x" * 1024
        yield b'"}'

    r = await c.patch(
        f"/api/students/{child}",
        content=chunks(),
        headers={**csrf(c), "Content-Type": "application/json"},
    )
    assert r.status_code == 413


# ---------------------------------------------------------------- PII-free logs


def test_provider_error_logs_only_type_and_code() -> None:
    body = json.dumps(
        {"error": {"type": "invalid_request_error", "code": "bad_sdp", "message": "Asha said hi"}}
    )
    assert realtime.error_code(body) == "invalid_request_error/bad_sdp"
    assert realtime.error_code("<html>Asha</html>") == "unparsed"


async def test_logs_never_contain_names_emails_or_words(
    new_client: NewClient, caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    name, words, doubt = "Zorawar Sentinel (synthetic)", "sentinel answer qq", "sentinel doubt zz"
    caplog.set_level(logging.DEBUG)
    username = f"sentinel-kid-{uuid.uuid4().hex[:6]}"
    c = await new_client()
    email = await signup_guardian(c)
    r = await c.post(
        "/api/students",
        json={
            "display_name": name,
            "grade": 6,
            "subjects": ["mathematics", "science"],
            "preferred_locale": "en-IN",
            "username": username,
            "password": CHILD_PASSWORD,
        },
        headers=csrf(c),
    )
    child = r.json()["id"]
    await c.get(f"/api/students/{child}/report")
    await child_signs_in(c, child)
    v = (
        await c.post(
            "/api/lessons",
            json={"lesson_id": "math.c6.fractions.o3-add-unlike.lesson", "locale": "en-IN"},
            headers=csrf(c),
        )
    ).json()
    sid = v["session_id"]
    await c.post(f"/api/lessons/{sid}/control", json={"action": "next"}, headers=csrf(c))
    await c.post(
        f"/api/lessons/{sid}/turn",
        json={"text": words, "attempt_key": "abcdefgh1"},
        headers=csrf(c),
    )
    await c.post(f"/api/lessons/{sid}/doubt", json={"text": doubt}, headers=csrf(c))
    # A provider rejection whose body echoes personal text must not reach the logs.
    monkeypatch.setattr(settings, "openai_api_key", SecretStr("sk-test-not-real"))

    def reject(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400, json={"error": {"type": "invalid_request_error", "message": f"{name} {email}"}}
        )

    monkeypatch.setattr(
        realtime,
        "create_call",
        partial(realtime.create_call, transport=httpx.MockTransport(reject)),
    )
    await c.post(
        "/api/voice/session",
        json={
            "sdp": "v=0\r\n" + "a" * 20,
            "purpose": "student_lesson",
            "lesson_id": "math.c6.fractions.o3-add-unlike.lesson",
            "locale": "en-IN",
        },
        headers=csrf(c),
    )
    emitted = "\n".join(JsonFormatter().format(rec) for rec in caplog.records)
    assert caplog.records, "nothing was logged, so the check would be vacuous"
    for secret in (name, "Zorawar", email, username, words, doubt):
        assert secret not in emitted, secret


# ---------------------------------------------------------------- session cap (SAFE-04)


async def test_parent_session_cap_hangs_up(new_client: NewClient) -> None:
    _, _, sid, call_id = await parent_call(new_client)
    hangups: list[str] = []

    def handle(request: httpx.Request) -> httpx.Response:
        hangups.append(request.url.path)
        return httpx.Response(200)

    async with FakeRealtime(load("idle")) as fake:
        runner = ParentCallRunner(
            cfg(fake.port, voice_max_session_minutes=0),
            redis_client,
            SessionLocal,
            sid,
            call_id,
            http_transport=httpx.MockTransport(handle),
        )
        await asyncio.wait_for(runner.run(), 30)
    assert hangups == [f"/v1/realtime/calls/{call_id}/hangup"]
    async with SessionLocal() as db:
        row = await db.get(ParentSession, sid)
        assert row is not None and row.status == "ended"
