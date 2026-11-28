"""Child profiles, schedules, kid mode, SAFE-01, SAFE-03 and cross-family isolation (AUTH-04)."""

import uuid

import pytest
from sqlalchemy import text

from app.deps import engine, get_redis
from tests.conftest import CHILD, NewClient, add_child, csrf, signup_guardian
from tests.roles import as_guardian, as_staff, as_student

SLOT = {"weekday": 2, "start": "19:00:00", "duration_min": 30, "subject": "mathematics"}


async def test_create_requires_consent(new_client: NewClient) -> None:
    c = await new_client()
    await signup_guardian(c, consent=False)
    r = await c.post("/api/students", json=CHILD, headers=csrf(c))
    assert r.status_code == 409 and r.json()["detail"]["error"] == "consent_required"


async def test_profile_crud_and_schedule(new_client: NewClient) -> None:
    c, child = await as_guardian(new_client)
    got = (await c.get(f"/api/students/{child}")).json()
    assert got["timezone"] == "Asia/Kolkata" and got["synthetic"] is True
    r = await c.patch(
        f"/api/students/{child}",
        json={"grade": 7, "subjects": ["science", "mathematics"], "goals": ["Fractions"]},
        headers=csrf(c),
    )
    assert r.status_code == 200
    assert r.json()["grade"] == 7 and r.json()["subjects"] == ["mathematics", "science"]
    r = await c.put(f"/api/students/{child}/schedule", json=[SLOT], headers=csrf(c))
    assert r.status_code == 200
    assert r.json()["schedule"][0]["start"] == "19:00:00"
    assert [s["id"] for s in (await c.get("/api/students")).json()] == [child]


@pytest.mark.parametrize(
    ("slots", "status"),
    [
        ([SLOT, {**SLOT, "start": "19:15:00"}], 422),  # overlap
        ([{**SLOT, "subject": "english"}], 422),  # not one of the child's subjects
        ([{**SLOT, "weekday": 7}], 422),
        ([{**SLOT, "duration_min": 500}], 422),
    ],
)
async def test_schedule_validation(
    new_client: NewClient, slots: list[dict[str, object]], status: int
) -> None:
    c, child = await as_guardian(new_client)
    assert (
        await c.put(f"/api/students/{child}/schedule", json=slots, headers=csrf(c))
    ).status_code == status


async def test_safe01_real_child_profiles_blocked(new_client: NewClient) -> None:
    c, child = await as_guardian(new_client)
    r = await c.post("/api/students", json={**CHILD, "synthetic": False}, headers=csrf(c))
    assert r.status_code == 403 and "SAFE-01" in r.json()["detail"]
    r = await c.patch(f"/api/students/{child}", json={"synthetic": False}, headers=csrf(c))
    assert r.status_code == 403
    async with engine.connect() as conn:  # the DB constraint is the backstop
        with pytest.raises(Exception, match="students_synthetic_only"):
            await conn.execute(
                text("UPDATE students SET synthetic = false WHERE id = :i"), {"i": child}
            )


@pytest.mark.parametrize("locale", ["mr-IN", "es", "fr-FR"])
async def test_planned_or_unknown_locale_rejected(new_client: NewClient, locale: str) -> None:
    c, _ = await as_guardian(new_client)
    r = await c.post("/api/students", json={**CHILD, "preferred_locale": locale}, headers=csrf(c))
    assert r.status_code == 422
    assert r.json()["detail"]["supported"] == ["en-IN", "hi-IN"]


# ------------------------------------------------------------------ cross-family isolation

STUDENT_ROUTES = [
    ("GET", "/api/students/{id}", None),
    ("PATCH", "/api/students/{id}", {"grade": 5}),
    ("PUT", "/api/students/{id}/schedule", [SLOT]),
    ("DELETE", "/api/students/{id}", None),
    ("POST", "/api/students/{id}/session", None),
]


@pytest.mark.parametrize(("method", "path", "body"), STUDENT_ROUTES)
async def test_cross_family_is_404(
    new_client: NewClient, method: str, path: str, body: object
) -> None:
    owner, child = await as_guardian(new_client)
    other, _ = await as_guardian(new_client)
    r = await other.request(method, path.format(id=child), json=body, headers=csrf(other))
    assert r.status_code == 404
    missing = await other.request(
        method, path.format(id=uuid.uuid4()), json=body, headers=csrf(other)
    )
    assert missing.status_code == 404  # indistinguishable from "does not exist"
    assert (await owner.get(f"/api/students/{child}")).json()["grade"] == 6  # untouched


async def test_cross_family_list_is_isolated(new_client: NewClient) -> None:
    a, child_a = await as_guardian(new_client)
    b, child_b = await as_guardian(new_client)
    assert [s["id"] for s in (await a.get("/api/students")).json()] == [child_a]
    assert [s["id"] for s in (await b.get("/api/students")).json()] == [child_b]


async def test_staff_see_no_child_data(new_client: NewClient) -> None:
    for role in ("reviewer", "admin"):
        c = await as_staff(new_client, role)
        assert (await c.get("/api/students")).status_code == 403


# ------------------------------------------------------------------ kid mode (AUTH-03)


async def test_student_session_replaces_guardian_session(new_client: NewClient) -> None:
    c, child = await as_student(new_client)
    me = (await c.get("/api/auth/me")).json()
    assert me["role"] == "student" and me["student_id"] == child and me["user_id"] is None
    assert (await c.get("/api/students")).status_code == 403
    home = (await c.get("/api/student/me")).json()
    assert home["display_name"] == CHILD["display_name"]
    assert home["chapters"][0]["title"] == "Fractions"


async def test_student_session_needs_consent(new_client: NewClient) -> None:
    c = await new_client()
    await signup_guardian(c)
    child = await add_child(c)
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "DELETE FROM consents WHERE family_id = (SELECT family_id FROM "
                "students WHERE id = :i)"
            ),
            {"i": child},
        )
    r = await c.post(f"/api/students/{child}/session", headers=csrf(c))
    assert r.status_code == 409


async def test_student_material_respects_grade_and_locale(new_client: NewClient) -> None:
    c, _ = await as_student(new_client)
    oid = "math.c6.fractions.o3-add-unlike"
    r = await c.get(f"/api/student/material/{oid}", params={"locale": "hi-IN"})
    assert r.status_code == 200
    body = r.json()
    assert body["draft_badge"] == "Draft – not yet teacher-reviewed"
    assert body["items"]
    assert all(i["is_draft"] == (i["review_status"] != "approved") for i in body["items"])
    assert any(i["is_draft"] for i in body["items"])
    assert body["items"][0]["kind"] == "explanation_step"
    assert body["items"][-1]["kind"] == "rubric"
    bad = await c.get(f"/api/student/material/{oid}", params={"locale": "mr-IN"})
    assert bad.status_code == 422


async def test_student_material_other_grade_is_404(new_client: NewClient) -> None:
    c = await new_client()
    await signup_guardian(c)
    child = await add_child(c, grade=4)
    await c.post(f"/api/students/{child}/session", headers=csrf(c))
    r = await c.get(
        "/api/student/material/math.c6.fractions.o1-equivalent", params={"locale": "en-IN"}
    )
    assert r.status_code == 404
    assert (await c.get("/api/student/me")).json()["chapters"] == []


# ------------------------------------------------------------------ SAFE-03 hard delete


SESSION_ID = "6b0f8f3e-1c1e-4c1e-9a43-2f5f6b7c8d9e"


async def test_delete_is_hard_across_all_tables_and_cache(new_client: NewClient) -> None:
    c, child = await as_guardian(new_client)
    await c.put(f"/api/students/{child}/schedule", json=[SLOT], headers=csrf(c))
    async with engine.begin() as conn:  # progress rows exist from Phase 2; simulate them here
        for table in ("objective_completion", "objective_mastery"):
            await conn.execute(
                text(
                    f"INSERT INTO {table} (student_id, objective_id) "  # noqa: S608
                    "VALUES (:s, 'math.c6.fractions.o1-equivalent')"
                ),
                {"s": child},
            )
        # Phase 2: a lesson session with one graded attempt
        await conn.execute(
            text(
                "INSERT INTO lesson_sessions (id, student_id, family_id, lesson_id, mode, locale,"
                " state, call_id) SELECT :sid, id, family_id,"
                " 'math.c6.fractions.o3-add-unlike.lesson', 'voice', 'en-IN', '{}', 'rtc_live'"
                " FROM students WHERE id = :s"
            ),
            {"s": child, "sid": SESSION_ID},
        )
        await conn.execute(
            text(
                "INSERT INTO attempts (id, session_id, student_id, question_id, attempt_key,"
                " purpose, answer_source, verdict, grader) VALUES (:a, :sid, :s, 'q', 'k',"
                " 'diagnostic', 'typed', 'correct', 'deterministic')"
            ),
            {"a": SESSION_ID, "sid": SESSION_ID, "s": child},
        )
        await conn.execute(
            text(
                "INSERT INTO revision_items (student_id, objective_id, step, due_at) "
                "VALUES (:s, 'math.c6.fractions.o1-equivalent', 0, now())"
            ),
            {"s": child},
        )
        await conn.execute(
            text(
                "INSERT INTO doubt_gaps (id, student_id, locale, question_text) "
                "VALUES (:i, :s, 'en-IN', 'why is the sky blue')"
            ),
            {"i": SESSION_ID, "s": child},
        )
        # Phase 6: windowed completion and a pending schedule-change preview
        await conn.execute(
            text(
                "INSERT INTO block_views (student_id, block_id, objective_id) "
                "VALUES (:s, 'b1', 'math.c6.fractions.o1-equivalent')"
            ),
            {"s": child},
        )
        await conn.execute(
            text(
                "INSERT INTO schedule_previews (id, family_id, guardian_user_id, student_id,"
                " change, before, after, expires_at) SELECT :i, s.family_id, u.id, s.id,"
                " '{}', '[]', '[]', now() FROM students s JOIN users u ON u.family_id ="
                " s.family_id WHERE s.id = :s"
            ),
            {"i": SESSION_ID, "s": child},
        )
    async with engine.connect() as conn:  # every student-owned table really has a row
        owned = (
            (
                await conn.execute(
                    text(
                        "SELECT table_name FROM information_schema.columns "
                        "WHERE table_schema = 'public' AND column_name = 'student_id'"
                    )
                )
            )
            .scalars()
            .all()
        )
        for table in owned:
            n = await conn.scalar(
                text(f"SELECT count(*) FROM {table} WHERE student_id = :s"),  # noqa: S608
                {"s": child},
            )
            assert n and n > 0, f"{table} has no row, so its deletion would be untested"
    redis = get_redis()
    # Keys the runtime really writes for a child (voice rate limit, request throttle).
    await redis.set(f"student:{child}:voice:sessions", 1)
    await redis.set(f"rl:lessons:{child}", 1)
    pubsub = redis.pubsub()
    await pubsub.subscribe(f"voice:{SESSION_ID}:cmd")
    await pubsub.get_message(timeout=1)

    r = await c.delete(f"/api/students/{child}", headers=csrf(c))
    assert r.status_code == 204
    msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=2)
    assert msg is not None and b'"stop"' in msg["data"]  # the live call is hung up
    await pubsub.aclose()  # type: ignore[no-untyped-call]

    async with engine.connect() as conn:
        tables = (
            (
                await conn.execute(
                    text(
                        "SELECT table_name FROM information_schema.columns "
                        "WHERE table_schema = 'public' AND column_name = 'student_id'"
                    )
                )
            )
            .scalars()
            .all()
        )
        assert set(tables) >= {
            "schedule_slots",
            "objective_completion",
            "objective_mastery",
            "lesson_sessions",
            "attempts",
            "revision_items",
            "doubt_gaps",
        }
        for table in tables:
            n = await conn.scalar(
                text(f"SELECT count(*) FROM {table} WHERE student_id = :s"),  # noqa: S608
                {"s": child},
            )
            assert n == 0, table
        assert (
            await conn.scalar(text("SELECT count(*) FROM students WHERE id = :s"), {"s": child})
            == 0
        )
        row = (
            await conn.execute(
                text(
                    "SELECT action, details::text FROM audit_log WHERE entity_id = :s "
                    "AND action = 'student.deleted'"
                ),
                {"s": child},
            )
        ).one()
        assert "Test Child" not in row.details  # no PII in the audit record
    assert await redis.exists(f"student:{child}:voice:sessions", f"rl:lessons:{child}") == 0
    assert (await c.get(f"/api/students/{child}")).status_code == 404
