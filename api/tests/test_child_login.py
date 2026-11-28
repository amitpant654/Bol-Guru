"""ADR-0012 (amends AUTH-03): each child signs in with their own username and password, which
the guardian sets. Kid mode is gone. The child's scope is unchanged: lessons and own progress."""

import uuid

from httpx import AsyncClient
from sqlalchemy import select, text

from app.deps import engine
from app.models import AuditLog
from tests.conftest import (
    CHILD,
    CHILD_PASSWORD,
    NewClient,
    add_child,
    csrf,
    signup_guardian,
)


async def family(new_client: NewClient) -> tuple[AsyncClient, str, str]:
    guardian = await new_client()
    await signup_guardian(guardian)
    username = f"kid-{uuid.uuid4().hex[:10]}"
    child = await add_child(guardian, username=username)
    return guardian, child, username


async def child_login(c: AsyncClient, username: str, password: str = CHILD_PASSWORD) -> int:
    r = await c.post("/api/auth/child-login", json={"username": username, "password": password})
    return r.status_code


async def test_child_signs_in_with_own_login_and_sees_only_their_lessons(
    new_client: NewClient,
) -> None:
    guardian, child, username = await family(new_client)
    out = (await guardian.get(f"/api/students/{child}")).json()
    assert out["username"] == username and out["can_sign_in"] is True and "password" not in out
    kid = await new_client()
    assert await child_login(kid, username.upper()) == 200  # usernames are case-insensitive
    me = (await kid.get("/api/auth/me")).json()
    assert (me["role"], me["student_id"], me["user_id"]) == ("student", child, None)
    home = (await kid.get("/api/student/me")).json()
    assert home["display_name"] == CHILD["display_name"]
    # Lessons and own progress only: no guardian routes.
    assert (await kid.get("/api/students")).status_code == 403
    assert (await kid.get(f"/api/students/{child}/report")).status_code == 403
    r = await kid.put(
        f"/api/students/{child}/login", json={"password": "x" * 12}, headers=csrf(kid)
    )
    assert r.status_code == 403
    # The guardian's own session is untouched (no more kid mode replacing it).
    assert (await guardian.get("/api/auth/me")).json()["role"] == "guardian"


async def test_kid_mode_is_gone(new_client: NewClient) -> None:
    guardian, child, _ = await family(new_client)
    r = await guardian.post(f"/api/students/{child}/session", headers=csrf(guardian))
    assert r.status_code in (404, 405)


async def test_wrong_password_and_lockout_per_username(new_client: NewClient) -> None:
    _, _, username = await family(new_client)
    kid = await new_client()
    assert await child_login(kid, username, "wrong-password-1") == 401
    assert await child_login(kid, f"nobody-{uuid.uuid4().hex[:6]}") == 401  # same answer
    for _ in range(4):
        await child_login(kid, username, "wrong-password-1")
    assert await child_login(kid, username) == 429  # even the right password, for 15 minutes


async def test_consent_is_required_before_a_child_signs_in(new_client: NewClient) -> None:
    _, child, username = await family(new_client)
    async with engine.begin() as conn:
        await conn.execute(
            text(
                "DELETE FROM consents WHERE family_id = "
                "(SELECT family_id FROM students WHERE id = :i)"
            ),
            {"i": child},
        )
    assert await child_login(await new_client(), username) == 403


async def test_username_must_be_unique_and_well_formed(new_client: NewClient) -> None:
    guardian, child, username = await family(new_client)
    r = await guardian.post(
        "/api/students",
        json={**CHILD, "username": username, "password": CHILD_PASSWORD},
        headers=csrf(guardian),
    )
    assert r.status_code == 409
    for bad in ("ab", "Has Space", "-dash-first", "a@b.c"):
        r = await guardian.put(
            f"/api/students/{child}/login", json={"username": bad}, headers=csrf(guardian)
        )
        assert r.status_code == 422, bad
    r = await guardian.put(
        f"/api/students/{child}/login", json={"password": "short"}, headers=csrf(guardian)
    )
    assert r.status_code == 422


async def test_reset_ends_the_childs_open_session_and_is_audited_without_secrets(
    new_client: NewClient,
) -> None:
    guardian, child, username = await family(new_client)
    kid = await new_client()
    assert await child_login(kid, username) == 200
    assert (await kid.get("/api/student/me")).status_code == 200
    new_name = f"kid-{uuid.uuid4().hex[:10]}"
    r = await guardian.put(
        f"/api/students/{child}/login",
        json={"username": new_name, "password": "a-new-password-9"},
        headers=csrf(guardian),
    )
    assert r.status_code == 200 and r.json()["username"] == new_name
    # The old sign-in no longer works anywhere.
    assert (await kid.get("/api/student/me")).status_code == 404
    assert (await kid.get("/api/auth/me")).status_code == 401
    assert await child_login(await new_client(), username) == 401
    assert await child_login(await new_client(), new_name, "a-new-password-9") == 200
    async with engine.connect() as conn:
        row = (
            await conn.execute(
                select(AuditLog.details).where(
                    AuditLog.action == "student.login_set", AuditLog.entity_id == child
                )
            )
        ).scalar_one()
    assert row == {"username_changed": True, "password_changed": True}
    assert new_name not in str(row) and "a-new-password-9" not in str(row)
