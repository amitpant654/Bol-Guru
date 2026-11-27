"""Helpers that give one signed-in client per role."""

from httpx import AsyncClient

from app.deps import engine
from tests.conftest import NewClient, add_child, csrf, login, make_staff, signup_guardian


async def as_guardian(new_client: NewClient) -> tuple[AsyncClient, str]:
    c = await new_client()
    await signup_guardian(c)
    return c, await add_child(c)


async def as_student(new_client: NewClient) -> tuple[AsyncClient, str]:
    c, child = await as_guardian(new_client)
    r = await c.post(f"/api/students/{child}/session", headers=csrf(c))
    assert r.status_code == 201, r.text
    return c, child


async def as_staff(new_client: NewClient, role: str) -> AsyncClient:
    c = await new_client()
    await login(c, await make_staff(engine, role))
    return c
