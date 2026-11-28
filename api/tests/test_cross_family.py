"""AUTH-04 sweep: EVERY /api route with a family-owned id in its path is called by another
family with a real id from family A, and must answer 404, exactly like a missing row.

New routes can't skip this: a route whose path parameter isn't classified below fails
`test_every_path_parameter_is_classified`, and a family-owned route without a request body
here fails `test_every_family_route_is_swept`.
"""

import re
import uuid
from datetime import UTC, datetime
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select

from app import schedule
from app.authz import Principal
from app.deps import SessionLocal
from app.models import ParentSession, Student, User
from tests.conftest import NewClient, add_child, csrf, login, signup_guardian
from tests.test_route_roles import api_routes

LESSON = "math.c6.fractions.o3-add-unlike.lesson"
FAMILY_PARAMS = {"student_id", "session_id", "preview_id"}
CONTENT_PARAMS = {"lesson_id", "objective_id", "name", "item_id", "locale"}  # not family-owned

# (method, path) -> JSON body that passes validation, so the 404 comes from the family scope.
BODIES: dict[tuple[str, str], Any] = {
    ("GET", "/api/students/{student_id}"): None,
    ("PATCH", "/api/students/{student_id}"): {},
    ("PUT", "/api/students/{student_id}/schedule"): [],
    ("DELETE", "/api/students/{student_id}"): None,
    ("POST", "/api/students/{student_id}/session"): None,
    ("GET", "/api/students/{student_id}/report"): None,
    ("GET", "/api/students/{student_id}/schedule-preview"): None,
    ("POST", "/api/schedule-previews/{preview_id}/confirm"): None,
    ("GET", "/api/parent/voice/{session_id}/events"): None,
    ("POST", "/api/voice/parent/{session_id}/stop"): None,
    ("POST", "/api/voice/parent/{session_id}/metrics"): {},
    ("GET", "/api/lessons/{session_id}"): None,
    ("POST", "/api/lessons/{session_id}/turn"): {"text": "3/4", "attempt_key": "abcdefgh"},
    ("POST", "/api/lessons/{session_id}/control"): {"action": "pause"},
    ("POST", "/api/lessons/{session_id}/locale"): {"locale": "hi-IN"},
    ("POST", "/api/lessons/{session_id}/doubt"): {"text": "why?"},
    ("POST", "/api/lessons/{session_id}/step"): {"block_id": "b", "step_index": 0},
    ("GET", "/api/lessons/{session_id}/material"): None,
    ("POST", "/api/lessons/{session_id}/metrics"): {},
    ("GET", "/api/lessons/{session_id}/events"): None,
}


def params(path: str) -> set[str]:
    return set(re.findall(r"\{([^}]+)\}", path))


def family_routes() -> list[tuple[str, str]]:
    return sorted({(m, p) for m, p, _ in api_routes() if params(p) & FAMILY_PARAMS})


def test_every_path_parameter_is_classified() -> None:
    unknown = {(m, p) for m, p, _ in api_routes() if params(p) - FAMILY_PARAMS - CONTENT_PARAMS}
    assert unknown == set()


def test_every_family_route_is_swept() -> None:
    assert set(family_routes()) == set(BODIES)


async def family(new_client: NewClient) -> dict[str, Any]:
    """A guardian, their child, a schedule preview, a parent session and a lesson session."""
    guardian = await new_client()
    email = await signup_guardian(guardian)
    child = await add_child(guardian, subjects=["mathematics", "science"])
    slot = [{"weekday": 2, "start": "17:00", "duration_min": 30, "subject": "science"}]
    assert (
        await guardian.put(f"/api/students/{child}/schedule", json=slot, headers=csrf(guardian))
    ).status_code == 200
    async with SessionLocal() as db:
        student = await db.get(Student, uuid.UUID(child))
        assert student is not None
        user = await db.scalar(select(User).where(User.email == email))
        assert user is not None
        p = Principal("guardian", user.id, student.family_id, None, "")
        change = schedule.ChangeIn(op="remove", subject="science", weekday=2)
        preview = await schedule.preview(db, p, student, change, None, datetime.now(UTC))
        ps = ParentSession(family_id=student.family_id, guardian_user_id=user.id, locale="en-IN")
        db.add(ps)
        await db.commit()
        ids = {"preview_id": str(preview.id), "parent_session_id": str(ps.id)}
    kid = await new_client()  # a second browser: the guardian starts kid mode there
    await login(kid, email)
    assert (await kid.post(f"/api/students/{child}/session", headers=csrf(kid))).status_code == 201
    r = await kid.post(
        "/api/lessons", json={"lesson_id": LESSON, "locale": "en-IN"}, headers=csrf(kid)
    )
    assert r.status_code == 201, r.text
    return {
        "guardian": guardian,
        "kid": kid,
        "student_id": child,
        "lesson_session_id": r.json()["session_id"],
        **ids,
    }


@pytest.fixture
async def families(new_client: NewClient) -> tuple[dict[str, Any], dict[str, Any]]:
    return await family(new_client), await family(new_client)


@pytest.mark.parametrize(("method", "path"), sorted(BODIES))
async def test_other_family_gets_404(
    families: tuple[dict[str, Any], dict[str, Any]], method: str, path: str
) -> None:
    a, b = families
    if path.startswith("/api/lessons/"):
        caller: AsyncClient = b["kid"]
        url = path.replace("{session_id}", a["lesson_session_id"])
    else:
        caller = b["guardian"]
        url = (
            path.replace("{student_id}", a["student_id"])
            .replace("{preview_id}", a["preview_id"])
            .replace("{session_id}", a["parent_session_id"])
        )
    body = BODIES[(method, path)]
    r = await caller.request(method, url, json=body, headers=csrf(caller))
    assert r.status_code == 404, (method, path, r.status_code, r.text)
    # The same request with a random id is indistinguishable (no existence oracle).
    random_url = re.sub(
        r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", str(uuid.uuid4()), url
    )
    r2 = await caller.request(method, random_url, json=body, headers=csrf(caller))
    assert (r2.status_code, r2.json()) == (404, r.json())
    # And family A's own data is untouched and still visible to family A.
    assert (await a["guardian"].get(f"/api/students/{a['student_id']}")).status_code == 200
