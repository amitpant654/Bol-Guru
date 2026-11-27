"""Migrations up/down, the prerequisite-cycle trigger, and seed idempotency (AUTH-07)."""

from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from app.config import settings
from app.seed import SeedError, run_seed
from tests.conftest import migrate, recreate_database


@pytest.fixture
async def scratch_db(request: pytest.FixtureRequest) -> Any:
    url = await recreate_database(f"bologuru_scratch_{request.node.name[:30].lower()}")
    engine = create_async_engine(url)
    yield url, engine
    await engine.dispose()


async def tables(engine: AsyncEngine) -> set[str]:
    async with engine.connect() as conn:
        rows = await conn.execute(
            text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
        )
        return {r[0] for r in rows} - {"alembic_version"}


async def test_upgrade_downgrade_upgrade(scratch_db: tuple[str, AsyncEngine]) -> None:
    url, engine = scratch_db
    await migrate(url, "upgrade", "head")
    full = await tables(engine)
    assert {"students", "content_variants", "objective_mastery", "objective_completion"} <= full
    await migrate(url, "downgrade", "base")
    assert await tables(engine) == set()
    await migrate(url, "upgrade", "head")
    assert await tables(engine) == full


async def test_prerequisite_cycle_rejected_by_database(
    scratch_db: tuple[str, AsyncEngine],
) -> None:
    url, engine = scratch_db
    await migrate(url, "upgrade", "head")
    await run_seed(engine, settings.model_copy(update={"seed_demo_data": False}))
    async with engine.connect() as conn:
        with pytest.raises(Exception, match="prerequisite cycle"):
            await conn.execute(
                text(
                    "INSERT INTO objective_prerequisites VALUES "
                    "('math.c6.fractions.o1-equivalent', 'math.c6.fractions.o3-add-unlike')"
                )
            )


SNAPSHOT_TABLES = [
    "grades",
    "subjects",
    "textbooks",
    "chapters",
    "topics",
    "objectives",
    "objective_prerequisites",
    "lessons",
    "practice_sets",
    "assessments",
    "content_items",
    "content_variants",
    "language_packs",
    "families",
    "users",
    "consents",
    "students",
    "schedule_slots",
]


async def snapshot(engine: AsyncEngine) -> dict[str, tuple[int, str]]:
    out = {}
    async with engine.connect() as conn:
        for t in SNAPSHOT_TABLES:
            # Row count plus an order-independent checksum of every row's content.
            row = (
                await conn.execute(
                    text(
                        f"SELECT count(*), coalesce(md5(string_agg(md5(x::text), '' ORDER BY "  # noqa: S608
                        f"md5(x::text))), '') FROM {t} x"
                    )
                )
            ).one()
            out[t] = (row[0], row[1])
    return out


async def test_seed_is_idempotent_and_keeps_reviews(scratch_db: tuple[str, AsyncEngine]) -> None:
    url, engine = scratch_db
    await migrate(url, "upgrade", "head")
    cfg = settings.model_copy(update={"seed_demo_data": True})
    first = await run_seed(engine, cfg)
    assert first["demo_children"] == 2 and first["variants"] == first["draft_variants"]
    before = await snapshot(engine)
    await run_seed(engine, cfg)
    assert await snapshot(engine) == before

    item = "math.c6.fractions.o3-add-unlike.step-1"
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "UPDATE content_variants SET review_status='approved' "
                "WHERE item_id=:i AND locale='en-IN'"
            ),
            {"i": item},
        )
    await run_seed(engine, cfg)  # unchanged body keeps its decision
    async with engine.connect() as conn:
        assert (
            await conn.scalar(
                text(
                    "SELECT review_status FROM content_variants WHERE item_id=:i AND locale='en-IN'"
                ),
                {"i": item},
            )
            == "approved"
        )

    async with engine.begin() as conn:  # simulate an authored edit: body hash differs
        await conn.execute(
            text(
                "UPDATE content_variants SET body_hash='stale' WHERE item_id=:i AND locale='en-IN'"
            ),
            {"i": item},
        )
    await run_seed(engine, cfg)
    async with engine.connect() as conn:
        assert (
            await conn.scalar(
                text(
                    "SELECT review_status FROM content_variants WHERE item_id=:i AND locale='en-IN'"
                ),
                {"i": item},
            )
            == "draft"
        )


async def test_seed_refuses_demo_data_in_production(scratch_db: tuple[str, AsyncEngine]) -> None:
    url, engine = scratch_db
    await migrate(url, "upgrade", "head")
    cfg = settings.model_copy(update={"seed_demo_data": True, "app_env": "production"})
    with pytest.raises(SeedError, match="AUTH-07"):
        await run_seed(engine, cfg)
    async with engine.connect() as conn:  # nothing written: the whole seed is one transaction
        assert await conn.scalar(text("SELECT count(*) FROM users")) == 0
