"""The one authorization policy layer (AUTH-01, AUTH-04).

- Every /api route declares the roles it allows with `Depends(require(...))`, or is listed in
  PUBLIC_ROUTES. tests/test_route_roles.py fails if a route does neither.
- Every query on family-owned data starts from `students_query` / `load_student` /
  `family_id_of`, which add the caller's family_id. Rows from another family are
  indistinguishable from missing rows: both are 404.
"""

import uuid
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException, Request
from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.demo import demo_action_error, demo_login_disabled
from app.deps import redis_client
from app.models import LessonSession, ParentSession, Student
from app.security import Role, csrf_valid, decode

REVOKED = "revoked:{jti}"  # ADR-0011: set on logout until the token would have expired

SESSION_COOKIE = "bg_session"
CSRF_COOKIE = "bg_csrf"
CSRF_HEADER = "X-CSRF-Token"
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}

# (method, path) pairs reachable without a session.
PUBLIC_ROUTES: set[tuple[str, str]] = {
    ("GET", "/api/health"),
    ("GET", "/api/auth/demo-accounts"),
    ("POST", "/api/auth/signup"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/child-login"),
    ("POST", "/api/auth/logout"),
    ("GET", "/api/consent/current"),
}


@dataclass(frozen=True)
class Principal:
    role: Role
    user_id: uuid.UUID | None  # None for student sessions
    family_id: uuid.UUID | None
    student_id: uuid.UUID | None
    jti: str
    epoch: int = 0  # students: must equal Student.session_epoch (a password reset ends sessions)


def principal_from_request(request: Request) -> Principal | None:
    token = request.cookies.get(SESSION_COOKIE)
    claims = decode(token) if token else None
    if claims is None:
        return None
    sub = uuid.UUID(claims.sub)
    return Principal(
        role=claims.role,
        user_id=None if claims.role == "student" else sub,
        family_id=uuid.UUID(claims.fid) if claims.fid else None,
        student_id=sub if claims.role == "student" else None,
        jti=claims.jti,
        epoch=claims.ver or 0,
    )


RoleDep = Callable[[Request], Coroutine[Any, Any, Principal]]


def require(*roles: Role) -> RoleDep:
    """Dependency: authenticate, enforce CSRF on mutations, and check the role."""

    async def dependency(request: Request) -> Principal:
        principal = principal_from_request(request)
        if principal is None or await redis_client.exists(REVOKED.format(jti=principal.jti)):
            raise HTTPException(401, "Not signed in")
        if demo_login_disabled(settings, principal.user_id or principal.student_id):
            raise HTTPException(401, "Demo access is disabled")
        if request.method not in SAFE_METHODS and not csrf_valid(
            principal.jti, request.headers.get(CSRF_HEADER)
        ):
            raise HTTPException(403, "Missing or invalid CSRF token")
        if principal.role not in roles:
            raise HTTPException(403, "Not allowed for this role")
        demo_error = demo_action_error(
            settings,
            principal.user_id,
            request.method,
            request.url.path,
            str(request.path_params.get("student_id", "")),
        )
        if demo_error:
            raise HTTPException(403, demo_error)
        return principal

    dependency.allowed_roles = roles  # type: ignore[attr-defined]  # read by the route meta-test
    return dependency


def family_id_of(principal: Principal) -> uuid.UUID:
    """The caller's family. Reviewers and admins have none and see no child data (404)."""
    if principal.family_id is None:
        raise HTTPException(404, "Not found")
    return principal.family_id


def students_query(principal: Principal) -> Select[Student]:
    """All student rows the caller may see: their family's, or only themselves as a student."""
    stmt = select(Student).where(Student.family_id == family_id_of(principal))
    if principal.role == "student":  # its own row, and only from a still-valid sign-in
        stmt = stmt.where(
            Student.id == principal.student_id, Student.session_epoch == principal.epoch
        )
    return stmt


async def load_student(db: AsyncSession, principal: Principal, student_id: uuid.UUID) -> Student:
    """Fetch one student through the family scope. Another family's student is a 404."""
    student = await db.scalar(students_query(principal).where(Student.id == student_id))
    if student is None:
        raise HTTPException(404, "Not found")
    return student


async def load_lesson_session(
    db: AsyncSession, principal: Principal, session_id: uuid.UUID
) -> LessonSession:
    """A lesson session the caller may act on: only the student's own, in their family."""
    if principal.role != "student":
        raise HTTPException(404, "Not found")
    sess = await db.scalar(
        select(LessonSession).where(
            LessonSession.id == session_id,
            LessonSession.student_id == principal.student_id,
            LessonSession.family_id == family_id_of(principal),
            LessonSession.student_id.in_(students_query(principal).with_only_columns(Student.id)),
        )
    )
    if sess is None:
        raise HTTPException(404, "Not found")
    return sess


async def load_parent_session(
    db: AsyncSession, principal: Principal, session_id: uuid.UUID
) -> ParentSession:
    """A parent assistant session: only the guardian who started it, in their family."""
    if principal.role != "guardian":
        raise HTTPException(404, "Not found")
    sess = await db.scalar(
        select(ParentSession).where(
            ParentSession.id == session_id,
            ParentSession.guardian_user_id == principal.user_id,
            ParentSession.family_id == family_id_of(principal),
        )
    )
    if sess is None:
        raise HTTPException(404, "Not found")
    return sess
