"""Integration tests: run against the real db and redis services from compose (profile `test`)."""

from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from redis.asyncio import Redis
from sqlalchemy import text

from app.deps import get_engine, get_redis
from app.health import WORKER_HEARTBEAT_KEY
from app.main import app


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


async def test_health_ok_against_real_services(client: AsyncClient) -> None:
    r = await client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["db"] == {"ok": True, "error": None}
    assert body["redis"] == {"ok": True, "error": None}
    assert body["phase"] == 7
    assert "configured" in body["voice"]
    assert r.headers["X-Request-ID"]


async def test_health_503_when_redis_unreachable(client: AsyncClient) -> None:
    dead = Redis.from_url("redis://127.0.0.1:1/0", socket_connect_timeout=0.5)
    app.dependency_overrides[get_redis] = lambda: dead
    r = await client.get("/api/health")
    await dead.aclose()
    assert r.status_code == 503
    body = r.json()
    assert body["redis"]["ok"] is False
    assert body["status"] == "degraded"
    assert body["worker"]["ok"] is False


async def test_worker_reported_from_heartbeat(client: AsyncClient) -> None:
    redis = get_redis()
    await redis.set(WORKER_HEARTBEAT_KEY, "2026-01-01T00:00:00+00:00", ex=5)
    r = await client.get("/api/health")
    assert r.json()["worker"]["ok"] is True
    await redis.delete(WORKER_HEARTBEAT_KEY)
    r = await client.get("/api/health")
    assert r.json()["worker"] == {
        "ok": False,
        "last_heartbeat": None,
        "error": "no recent heartbeat",
    }


async def test_migration_enabled_pgvector() -> None:
    async with get_engine().connect() as conn:
        found = await conn.scalar(text("SELECT 1 FROM pg_extension WHERE extname = 'vector'"))
    assert found == 1


def test_demo_logins_are_offered_only_where_they_are_seeded() -> None:
    """AUTH-07: the sign-in page lists the synthetic demo logins in development; never in
    production, never without the demo seed, and an overridden DEMO_PASSWORD is never echoed."""
    from pydantic import SecretStr

    from app.config import settings
    from app.health import demo_accounts

    dev = settings.model_copy(update={"app_env": "development", "seed_demo_data": True})
    demo = demo_accounts(dev)
    assert demo is not None and demo.password == "bologuru-demo"
    assert [(a.role, a.email) for a in demo.accounts] == [
        ("guardian", "guardian@demo.bologuru.test"),
        ("child", "asha-demo"),  # children sign in with a username (ADR-0012)
        ("child", "kabir-demo"),
        ("reviewer", "reviewer@demo.bologuru.test"),
        ("admin", "admin@demo.bologuru.test"),
    ]
    custom = demo_accounts(dev.model_copy(update={"demo_password": SecretStr("my-own-secret-1")}))
    assert custom is not None and custom.password is None
    assert demo_accounts(dev.model_copy(update={"seed_demo_data": False})) is None
    assert demo_accounts(dev.model_copy(update={"app_env": "production"})) is None
