"""Idempotent seed, run by the one-shot `migrate` service after `alembic upgrade head`.

1. Loads content/ (curriculum, language packs, chapters, objectives) and refuses to write
   anything if the content linter reports errors.
2. Upserts everything by stable id. A locale variant keeps its review decision while its body is
   unchanged; if the authored body changes, it goes back to `draft` for re-review.
3. With SEED_DEMO_DATA=true (refused when APP_ENV=production, AUTH-07), creates the demo
   guardian, two synthetic children, a reviewer and an admin. Existing accounts are left alone.

Running it any number of times yields the same rows.
"""

import asyncio
import hashlib
import json
import logging
import sys
import uuid
from datetime import date, time
from pathlib import Path
from typing import Any

from sqlalchemy import case, delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncConnection, AsyncEngine, create_async_engine

from app.config import Settings, refuse_unsafe, settings
from app.consent import CONSENT_VERSION
from app.content.lint import lint_tree
from app.content.loader import CONTAINER_OF, ContentTree, load_tree
from app.health import DEMO_DOMAIN  # .test is reserved (RFC 2606): never a real mailbox
from app.logs import configure_logging
from app.models import (
    Assessment,
    AuditLog,
    Chapter,
    Consent,
    ContentItem,
    ContentVariant,
    Family,
    Grade,
    LanguagePack,
    Lesson,
    Objective,
    ObjectivePrerequisite,
    PracticeSet,
    ScheduleSlot,
    Student,
    Subject,
    Textbook,
    Topic,
    User,
)
from app.security import hash_password

log = logging.getLogger("app.seed")

DEMO_NS = uuid.UUID("6f0b2f4e-0d8f-4e55-9b7c-1c5d3e0a9b10")


class SeedError(Exception):
    pass


def body_hash(body: dict[str, Any]) -> str:
    canonical = json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def _d(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


async def _upsert(
    conn: AsyncConnection, model: Any, rows: list[dict[str, Any]], keys: list[str]
) -> None:
    if not rows:
        return
    stmt = insert(model).values(rows)
    update = {c: stmt.excluded[c] for c in rows[0] if c not in keys}
    stmt = (
        stmt.on_conflict_do_update(index_elements=keys, set_=update)
        if update
        else stmt.on_conflict_do_nothing(index_elements=keys)
    )
    await conn.execute(stmt)


async def seed_content(conn: AsyncConnection, tree: ContentTree) -> dict[str, int]:
    cur = tree.curriculum
    await _upsert(conn, Grade, [{"id": g, "version": 1} for g in cur["grades"]], ["id"])
    await _upsert(
        conn,
        Subject,
        [{"id": s["id"], "names": s["names"], "version": 1} for s in cur["subjects"]],
        ["id"],
    )
    await _upsert(
        conn,
        LanguagePack,
        [
            {
                "code": p["code"],
                "script": p["script"],
                "version": p["version"],
                "status": p["status"],
                "data": p,
            }
            for p in tree.packs.values()
        ],
        ["code"],
    )

    for ch in tree.chapters:
        tb, chap = ch.data["textbook"], ch.data["chapter"]
        await _upsert(
            conn,
            Textbook,
            [
                {
                    "id": tb["id"],
                    "grade_id": tb["class"],
                    "subject_id": tb["subject"],
                    "title": tb["title"],
                    "medium": tb["medium"],
                    "edition": tb["edition"],
                    "ncert_code": tb["ncert_code"],
                    "source_url": tb["source_url"],
                    "verification_status": tb["verification_status"],
                    "verified_at": _d(tb["verified_at"]),
                    "verified_by": tb["verified_by"],
                    "version": tb["version"],
                }
            ],
            ["id"],
        )
        await _upsert(
            conn,
            Chapter,
            [
                {
                    "id": chap["id"],
                    "textbook_id": tb["id"],
                    "number": chap["number"],
                    "title": chap["title"],
                    "source_url": chap["source_url"],
                    "verification_status": chap["verification_status"],
                    "verified_at": _d(chap["verified_at"]),
                    "verified_by": chap["verified_by"],
                    "version": chap["version"],
                }
            ],
            ["id"],
        )
        await _upsert(
            conn,
            Topic,
            [
                {
                    "id": t["id"],
                    "chapter_id": chap["id"],
                    "titles": t["titles"],
                    "position": i,
                    "version": t["version"],
                }
                for i, t in enumerate(ch.data["topics"], start=1)
            ],
            ["id"],
        )

    objectives = list(tree.objectives.values())
    await _upsert(
        conn,
        Objective,
        [
            {
                "id": o.id,
                "topic_id": o.topic_id,
                "titles": o.data["titles"],
                "position": o.position,
                "entry_point": "entry_point" in o.data,
                "mastery": o.data["mastery"],
                "rights": o.data["rights"],
                "provenance": o.data["provenance"],
                "version": o.data["version"],
            }
            for o in objectives
        ],
        ["id"],
    )

    ids = [o.id for o in objectives]
    await conn.execute(
        delete(ObjectivePrerequisite).where(ObjectivePrerequisite.objective_id.in_(ids))
    )
    edges = [
        {"objective_id": o.id, "prerequisite_id": p}
        for o in objectives
        for p in o.data["prerequisites"]
    ]
    if edges:
        await conn.execute(insert(ObjectivePrerequisite).values(edges))

    for model, suffix in (
        (Lesson, "lesson"),
        (PracticeSet, "practice"),
        (Assessment, "assessment"),
    ):
        await _upsert(
            conn,
            model,
            [
                {"id": f"{o.id}.{suffix}", "objective_id": o.id, "version": o.data["version"]}
                for o in objectives
            ],
            ["id"],
        )
    container_ids = {"lesson": "lesson", "practice_set": "practice", "assessment": "assessment"}

    item_rows: list[dict[str, Any]] = []
    variant_rows: list[dict[str, Any]] = []
    positions: dict[tuple[str, str], int] = {}
    for o in objectives:
        for item in o.data["items"]:
            container = CONTAINER_OF[item["kind"]]
            pos = positions[(o.id, item["kind"])] = positions.get((o.id, item["kind"]), 0) + 1
            item_rows.append(
                {
                    "id": item["id"],
                    "objective_id": o.id,
                    "container": container,
                    "container_id": (
                        o.id if container == "objective" else f"{o.id}.{container_ids[container]}"
                    ),
                    "kind": item["kind"],
                    "position": pos,
                    "structure": item["structure"],
                    "rights": o.data["rights"],
                    "provenance": o.data["provenance"],
                    "version": o.data["version"],
                }
            )
            for locale, raw in item.get("locales", {}).items():
                body = {k: v for k, v in raw.items() if k != "needs_native_review"}
                variant_rows.append(
                    {
                        "item_id": item["id"],
                        "locale": locale,
                        "body": body,
                        "body_hash": body_hash(body),
                        "needs_native_review": bool(raw.get("needs_native_review", False)),
                    }
                )
    # Explicit reviewer changes survive later source-content refreshes.
    authored = set(await conn.scalars(select(AuditLog.entity_id).where(
        AuditLog.entity_type == "content_item",
        AuditLog.action.in_(["content.created", "content.edited"]),
    )))
    await conn.execute(
        delete(ContentItem).where(
            ContentItem.objective_id.in_(ids),
            ContentItem.id.not_in([r["id"] for r in item_rows] + list(authored)),
        )
    )
    await _upsert(conn, ContentItem, [r for r in item_rows if r["id"] not in authored], ["id"])
    variant_rows = [r for r in variant_rows if r["item_id"] not in authored]

    if variant_rows:
        stmt = insert(ContentVariant).values(variant_rows)
        changed = ContentVariant.body_hash != stmt.excluded.body_hash
        await conn.execute(
            stmt.on_conflict_do_update(
                index_elements=["item_id", "locale"],
                set_={
                    "body": stmt.excluded.body,
                    "body_hash": stmt.excluded.body_hash,
                    "needs_native_review": stmt.excluded.needs_native_review,
                    # Changed text must be reviewed again; unchanged text keeps its decision.
                    "review_status": case((changed, "draft"), else_=ContentVariant.review_status),
                    "reviewed_by": case((changed, None), else_=ContentVariant.reviewed_by),
                    "reviewed_at": case((changed, None), else_=ContentVariant.reviewed_at),
                    "review_note": case((changed, None), else_=ContentVariant.review_note),
                },
            )
        )
    return {
        "objectives": len(objectives),
        "items": len(item_rows),
        "variants": len(variant_rows),
        "language_packs": len(tree.packs),
    }


def demo_id(name: str) -> uuid.UUID:
    return uuid.uuid5(DEMO_NS, name)


DEMO_CHILDREN = [
    # Clearly synthetic names; grade 6 matches the seeded Maths chapter.
    {
        "key": "child-asha",
        "username": "asha-demo",
        "display_name": "Asha (synthetic)",
        "grade": 6,
        "subjects": ["mathematics", "english", "science"],
        "preferred_locale": "hi-IN",
        "goals": ["Get confident with fractions"],
        "schedule": [(0, time(17, 0), 30, "mathematics"), (2, time(17, 0), 30, "science")],
    },
    {
        "key": "child-kabir",
        "username": "kabir-demo",
        "display_name": "Kabir (synthetic)",
        "grade": 4,
        "subjects": ["mathematics", "english"],
        "preferred_locale": "en-IN",
        "goals": ["Read aloud every day"],
        "schedule": [(1, time(18, 30), 20, "english")],
    },
]


async def seed_demo(conn: AsyncConnection, cfg: Settings) -> dict[str, int]:
    if cfg.is_production:
        raise SeedError("SEED_DEMO_DATA=true is refused when APP_ENV=production (AUTH-07)")
    password = hash_password(cfg.demo_password.get_secret_value())
    family_id = demo_id("family")
    await _upsert(conn, Family, [{"id": family_id}], ["id"])
    users = [
        {
            "id": demo_id("guardian"),
            "email": f"guardian@{DEMO_DOMAIN}",
            "role": "guardian",
            "family_id": family_id,
        },
        {
            "id": demo_id("reviewer"),
            "email": f"reviewer@{DEMO_DOMAIN}",
            "role": "reviewer",
            "family_id": None,
        },
        {
            "id": demo_id("admin"),
            "email": f"admin@{DEMO_DOMAIN}",
            "role": "admin",
            "family_id": None,
        },
    ]
    # Insert-only: never overwrite an existing account's password or role.
    await conn.execute(
        insert(User)
        .values([{**u, "password_hash": password} for u in users])
        .on_conflict_do_nothing()
    )
    await conn.execute(
        insert(Consent)
        .values(
            id=demo_id("consent"),
            family_id=family_id,
            guardian_user_id=demo_id("guardian"),
            version=CONSENT_VERSION,
        )
        .on_conflict_do_nothing()
    )
    for child in DEMO_CHILDREN:
        sid = demo_id(str(child["key"]))
        created = await conn.execute(
            insert(Student)
            .values(
                id=sid,
                family_id=family_id,
                display_name=child["display_name"],
                grade=child["grade"],
                subjects=child["subjects"],
                preferred_locale=child["preferred_locale"],
                goals=child["goals"],
                timezone=cfg.app_timezone,
                synthetic=True,
            )
            .on_conflict_do_nothing()
            .returning(Student.id)
        )
        # ADR-0012: the demo child's own sign-in, only if none is set (keeps a guardian's reset).
        await conn.execute(
            update(Student)
            .where(Student.id == sid, Student.username.is_(None))
            .values(username=child["username"], password_hash=password)
        )
        if created.first() is not None:  # schedule only for a freshly created demo child
            slots: list[tuple[int, time, int, str]] = child["schedule"]  # type: ignore[assignment]
            await conn.execute(
                insert(ScheduleSlot)
                .values(
                    [
                        {
                            "id": demo_id(f"{child['key']}-slot-{i}"),
                            "student_id": sid,
                            "weekday": w,
                            "local_start_time": t,
                            "duration_min": d,
                            "subject": s,
                        }
                        for i, (w, t, d, s) in enumerate(slots)
                    ]
                )
                .on_conflict_do_nothing()
            )
    return {"demo_users": len(users), "demo_children": len(DEMO_CHILDREN)}


async def run_seed(engine: AsyncEngine, cfg: Settings) -> dict[str, int]:
    tree = load_tree(Path(cfg.content_dir))
    errors = lint_tree(tree)
    if errors:
        raise SeedError(f"content has {len(errors)} error(s); first: {errors[0]}")
    async with engine.begin() as conn:
        counts = await seed_content(conn, tree)
        if cfg.seed_demo_data:
            counts |= await seed_demo(conn, cfg)
        counts["draft_variants"] = int(
            await conn.scalar(
                select(func.count())
                .select_from(ContentVariant)
                .where(ContentVariant.review_status == "draft")
            )
            or 0
        )
    return counts


async def _amain() -> dict[str, int]:
    engine = create_async_engine(settings.database_url)
    try:
        return await run_seed(engine, settings)
    finally:
        await engine.dispose()


def main() -> None:
    configure_logging(settings.log_level)
    refuse_unsafe(settings)  # DEP-04
    try:
        counts = asyncio.run(_amain())
    except SeedError as exc:
        log.error("seed refused: %s", exc)
        sys.exit(1)
    log.info("seed complete: %s", json.dumps(counts, sort_keys=True))


if __name__ == "__main__":
    main()
