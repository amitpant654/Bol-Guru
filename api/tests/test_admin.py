from tests.conftest import PASSWORD, NewClient, csrf, login
from tests.roles import as_guardian, as_staff


async def test_admin_reads_audit_without_pii(new_client: NewClient) -> None:
    await as_guardian(new_client)  # produces student.created
    c = await as_staff(new_client, "admin")
    rows = (await c.get("/api/admin/audit", params={"limit": 50})).json()
    assert any(r["action"] == "student.created" for r in rows)
    assert all("Test Child" not in str(r["details"]) for r in rows)


async def test_admin_creates_reviewer_who_can_sign_in(new_client: NewClient) -> None:
    c = await as_staff(new_client, "admin")
    r = await c.post(
        "/api/admin/users",
        json={"email": "Rev.New@example.test", "password": PASSWORD, "role": "reviewer"},
        headers=csrf(c),
    )
    assert r.status_code == 201
    rev = await new_client()
    await login(rev, "rev.new@example.test")
    assert (await rev.get("/api/review/items")).status_code == 200
    bad = await c.post(
        "/api/admin/users",
        json={"email": "g@example.test", "password": PASSWORD, "role": "guardian"},
        headers=csrf(c),
    )
    assert bad.status_code == 422
