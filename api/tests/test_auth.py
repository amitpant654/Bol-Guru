from httpx import AsyncClient

from tests.conftest import PASSWORD, NewClient, csrf, signup_guardian


async def test_signup_sets_httponly_session_and_readable_csrf(client: AsyncClient) -> None:
    r = await client.post(
        "/api/auth/signup", json={"email": "New.Parent@Example.test", "password": PASSWORD}
    )
    assert r.status_code == 201
    cookies = r.headers.get_list("set-cookie")
    session = next(c for c in cookies if c.startswith("bg_session="))
    csrf_cookie = next(c for c in cookies if c.startswith("bg_csrf="))
    assert "HttpOnly" in session and "SameSite=lax" in session
    assert "HttpOnly" not in csrf_cookie
    me = (await client.get("/api/auth/me")).json()
    assert me["role"] == "guardian" and me["consent_current"] is False


async def test_duplicate_email_is_case_insensitive(new_client: NewClient) -> None:
    c = await new_client()
    email = await signup_guardian(c, consent=False)
    r = await (await new_client()).post(
        "/api/auth/signup", json={"email": email.upper(), "password": PASSWORD}
    )
    assert r.status_code == 409


async def test_short_password_rejected(client: AsyncClient) -> None:
    r = await client.post("/api/auth/signup", json={"email": "x@example.test", "password": "short"})
    assert r.status_code == 422


async def test_login_logout_and_wrong_password(new_client: NewClient) -> None:
    email = await signup_guardian(await new_client(), consent=False)
    c = await new_client()
    assert (
        await c.post("/api/auth/login", json={"email": email, "password": "wrong-password!"})
    ).status_code == 401
    assert (
        await c.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    ).status_code == 200
    assert (await c.get("/api/auth/me")).status_code == 200
    assert (await c.post("/api/auth/logout")).status_code == 204
    assert (await c.get("/api/auth/me")).status_code == 401


async def test_login_rate_limited_after_five_failures(new_client: NewClient) -> None:
    email = await signup_guardian(await new_client(), consent=False)
    c = await new_client()
    for _ in range(5):
        await c.post("/api/auth/login", json={"email": email, "password": "wrong-password!"})
    r = await c.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert r.status_code == 429


async def test_consent_flow(new_client: NewClient) -> None:
    c = await new_client()
    await signup_guardian(c, consent=False)
    stale = await c.post("/api/consent", json={"version": "old"}, headers=csrf(c))
    assert stale.status_code == 409
    cur = (await c.get("/api/consent/current")).json()
    assert (
        await c.post("/api/consent", json={"version": cur["version"]}, headers=csrf(c))
    ).status_code == 201
    # Accepting twice is idempotent.
    assert (
        await c.post("/api/consent", json={"version": cur["version"]}, headers=csrf(c))
    ).status_code == 201
    assert (await c.get("/api/auth/me")).json()["consent_current"] is True
