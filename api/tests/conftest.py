"""Test harness: a dedicated database (DATABASE_URL points at bologuru_test in compose), rebuilt
once per session with `alembic upgrade head` and the seed. Tests never touch the dev database.
"""

import asyncio
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.config import settings
from app.main import app
from app.seed import run_seed

API_ROOT = Path(__file__).resolve().parent.parent
PASSWORD = "correct-horse-battery"


async def recreate_database(name: str) -> str:
    """Drop and create database `name` on the same server; return its URL."""
    url = make_url(settings.database_url)
    admin = create_async_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    async with admin.connect() as conn:
        await conn.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
        await conn.execute(text(f'CREATE DATABASE "{name}"'))
    await admin.dispose()
    return url.set(database=name).render_as_string(hide_password=False)


def alembic(url: str, *args: str) -> None:
    cfg = Config(str(API_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_ROOT / "migrations"))
    cfg.attributes["database_url"] = url
    getattr(command, args[0])(cfg, *args[1:])


async def migrate(url: str, *args: str) -> None:
    # env.py calls asyncio.run, so run Alembic in a worker thread.
    await asyncio.to_thread(alembic, url, *args)


@pytest.fixture(scope="session", autouse=True)
async def database() -> AsyncIterator[None]:
    name = make_url(settings.database_url).database
    assert name and name.endswith("_test"), "tests must run against a *_test database"
    url = await recreate_database(name)
    await migrate(url, "upgrade", "head")
    engine = create_async_engine(url)
    await run_seed(engine, settings.model_copy(update={"seed_demo_data": False}))
    await engine.dispose()
    yield


@pytest.fixture(autouse=True)
async def _signup_bucket() -> None:
    """The service-wide signup limit (SAFE-04) would trip across hundreds of test signups."""
    from app.deps import redis_client

    await redis_client.delete("rl:signup:anonymous")


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()


NewClient = Callable[[], Awaitable[AsyncClient]]


@pytest.fixture
async def new_client() -> AsyncIterator[NewClient]:
    """Each call returns an independent client (its own cookie jar)."""
    made: list[AsyncClient] = []

    async def make() -> AsyncClient:
        c = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
        made.append(c)
        return c

    yield make
    for c in made:
        await c.aclose()


def csrf(c: AsyncClient) -> dict[str, str]:
    return {"X-CSRF-Token": c.cookies.get("bg_csrf") or ""}


async def signup_guardian(c: AsyncClient, consent: bool = True) -> str:
    email = f"g-{uuid.uuid4().hex[:10]}@example.test"
    r = await c.post("/api/auth/signup", json={"email": email, "password": PASSWORD})
    assert r.status_code == 201, r.text
    if consent:
        cur = (await c.get("/api/consent/current")).json()
        r = await c.post("/api/consent", json={"version": cur["version"]}, headers=csrf(c))
        assert r.status_code == 201, r.text
    return email


CHILD = {
    "display_name": "Test Child (synthetic)",
    "grade": 6,
    "subjects": ["mathematics"],
    "preferred_locale": "en-IN",
    "goals": [],
}


CHILD_PASSWORD = "child-password-123"


async def add_child(c: AsyncClient, **overrides: object) -> str:
    """A synthetic child with their own sign-in (ADR-0012): a unique username and CHILD_PASSWORD."""
    body = {**CHILD, "username": f"kid-{uuid.uuid4().hex[:10]}", "password": CHILD_PASSWORD}
    r = await c.post("/api/students", json={**body, **overrides}, headers=csrf(c))
    assert r.status_code == 201, r.text
    return str(r.json()["id"])


async def child_signs_in(c: AsyncClient, child: str) -> None:
    """The child signs in on this client with their own username (what kid mode used to do).
    `c` must currently be the child's guardian, who can read the username."""
    username = (await c.get(f"/api/students/{child}")).json()["username"]
    r = await c.post(
        "/api/auth/child-login", json={"username": username, "password": CHILD_PASSWORD}
    )
    assert r.status_code == 200, r.text


async def make_staff(engine: AsyncEngine, role: str) -> str:
    """Reviewer/admin accounts are not self-service; create one directly."""
    from app.security import hash_password

    email = f"{role}-{uuid.uuid4().hex[:10]}@example.test"
    async with engine.begin() as conn:
        await conn.execute(
            text("INSERT INTO users (id, email, password_hash, role) VALUES (:i, :e, :p, :r)"),
            {"i": uuid.uuid4(), "e": email, "p": hash_password(PASSWORD), "r": role},
        )
    return email


async def login(c: AsyncClient, email: str) -> None:
    r = await c.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 200, r.text
