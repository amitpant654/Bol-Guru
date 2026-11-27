"""AUTH-01: every /api route declares its allowed roles, and the declaration is enforced."""

import re
from typing import Any

import pytest
from fastapi.routing import APIRoute
from httpx import AsyncClient

from app.authz import PUBLIC_ROUTES
from app.main import app
from tests.conftest import NewClient, csrf
from tests.roles import as_guardian, as_staff, as_student

ROLES = ("guardian", "student", "reviewer", "admin")


def declared_roles(route: APIRoute) -> tuple[str, ...] | None:
    stack = list(route.dependant.dependencies)
    while stack:
        dep = stack.pop()
        roles = getattr(dep.call, "allowed_roles", None)
        if roles is not None:
            return tuple(roles)
        stack.extend(dep.dependencies)
    return None


def walk(routes: list[Any]) -> list[APIRoute]:
    # FastAPI 0.16x wraps included routers lazily (`original_router`); unwrap them.
    out: list[APIRoute] = []
    for r in routes:
        if isinstance(r, APIRoute):
            out.append(r)
        elif hasattr(r, "original_router"):
            out.extend(walk(r.original_router.routes))
    return out


def api_routes() -> list[tuple[str, str, APIRoute]]:
    return [
        (method, r.path, r)
        for r in walk(app.routes)
        if r.path.startswith("/api/")
        for method in sorted(r.methods or ())
    ]


def test_route_discovery_is_not_vacuous() -> None:
    paths = {p for _, p, _ in api_routes()}
    assert {"/api/health", "/api/students/{student_id}", "/api/review/items"} <= paths
    assert len(api_routes()) >= 20


def test_every_route_declares_roles_or_is_public() -> None:
    missing = [
        (m, p)
        for m, p, r in api_routes()
        if declared_roles(r) is None and (m, p) not in PUBLIC_ROUTES
    ]
    assert missing == []
    # No route is both public and role-gated.
    both = [(m, p) for m, p, r in api_routes() if declared_roles(r) and (m, p) in PUBLIC_ROUTES]
    assert both == []


GATED = [(m, p, declared_roles(r)) for m, p, r in api_routes() if declared_roles(r)]


def fill(path: str) -> str:
    return re.sub(r"\{[^}]+\}", "00000000-0000-0000-0000-000000000000", path)


async def call(c: AsyncClient, method: str, path: str) -> int:
    body: Any = {} if method in {"POST", "PUT", "PATCH"} else None
    r = await c.request(method, fill(path), json=body, headers=csrf(c))
    return r.status_code


@pytest.mark.parametrize(
    ("method", "path", "allowed"), GATED, ids=[f"{m} {p}" for m, p, _ in GATED]
)
async def test_roles_enforced(
    method: str, path: str, allowed: tuple[str, ...], new_client: NewClient
) -> None:
    clients: dict[str, AsyncClient] = {
        "guardian": (await as_guardian(new_client))[0],
        "student": (await as_student(new_client))[0],
        "reviewer": await as_staff(new_client, "reviewer"),
        "admin": await as_staff(new_client, "admin"),
    }
    assert await call(await new_client(), method, path) == 401  # anonymous
    for role, c in clients.items():
        status = await call(c, method, path)
        if role in allowed:
            assert status not in (401, 403), f"{role} should be allowed: {status}"
        else:
            assert status == 403, f"{role} should be denied: {status}"


async def test_mutation_without_csrf_is_rejected(new_client: NewClient) -> None:
    c, child = await as_guardian(new_client)
    r = await c.patch(f"/api/students/{child}", json={"grade": 7})
    assert r.status_code == 403
    r = await c.patch(f"/api/students/{child}", json={"grade": 7}, headers={"X-CSRF-Token": "x"})
    assert r.status_code == 403


async def test_mutation_must_be_json(new_client: NewClient) -> None:
    c, child = await as_guardian(new_client)
    r = await c.patch(
        f"/api/students/{child}",
        content=b"grade=7",
        headers={**csrf(c), "Content-Type": "application/x-www-form-urlencoded"},
    )
    assert r.status_code == 415
