import time
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from redis.asyncio import Redis
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.authz import CSRF_COOKIE, REVOKED, SESSION_COOKIE, Principal, require, students_query
from app.config import settings
from app.consent import CONSENT_VERSION
from app.demo import demo_login_disabled, demo_staff_read_only
from app.deps import get_db, get_redis
from app.models import Consent, Family, OnboardingDraft, Student, User
from app.ratelimit import throttle
from app.security import (
    ChildUsername,
    Email,
    Role,
    csrf_token,
    decode,
    encode,
    hash_password,
    issue_token,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])

LOGIN_MAX_FAILURES = 5
LOGIN_WINDOW_S = 15 * 60
SIGNUP_PER_MINUTE = 120  # service-wide: there is no trustworthy client IP (ADR-0011)


class Credentials(BaseModel):
    email: Email
    password: str = Field(min_length=10, max_length=200)


class SignupCredentials(Credentials):
    onboarding: bool = False  # opt in for the homepage journey; preserve existing API clients


class ChildCredentials(BaseModel):
    username: ChildUsername
    password: str = Field(min_length=10, max_length=200)


class Me(BaseModel):
    role: Role
    user_id: uuid.UUID | None
    family_id: uuid.UUID | None
    student_id: uuid.UUID | None
    consent_current: bool | None = None
    student_display_name: str | None = None
    onboarding_required: bool = False
    demo_read_only: bool = False


def set_session(
    response: Response,
    sub: uuid.UUID,
    role: Role,
    family_id: uuid.UUID | None,
    hours: int,
    ver: int | None = None,
) -> None:
    claims = issue_token(sub, role, family_id, hours, ver)
    max_age = hours * 3600
    secure = settings.is_production
    response.set_cookie(
        SESSION_COOKIE,
        encode(claims),
        max_age=max_age,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/",
    )
    # Readable by page JS so it can echo it in X-CSRF-Token (signed double-submit).
    response.set_cookie(
        CSRF_COOKIE,
        csrf_token(claims.jti),
        max_age=max_age,
        httponly=False,
        secure=secure,
        samesite="lax",
        path="/",
    )


async def consent_current(db: AsyncSession, family_id: uuid.UUID) -> bool:
    count = await db.scalar(
        select(func.count())
        .select_from(Consent)
        .where(Consent.family_id == family_id, Consent.version == CONSENT_VERSION)
    )
    return bool(count)


async def onboarding_required(db: AsyncSession, user_id: uuid.UUID | None) -> bool:
    return bool(
        await db.scalar(
            select(OnboardingDraft.guardian_user_id).where(
                OnboardingDraft.guardian_user_id == user_id,
                ~OnboardingDraft.completed,
            )
        )
    )


def clear_session(response: Response) -> None:
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")


@router.post(
    "/signup",
    status_code=201,
    dependencies=[Depends(throttle("signup", SIGNUP_PER_MINUTE, anonymous=True))],
)
async def signup(
    body: SignupCredentials, response: Response, db: Annotated[AsyncSession, Depends(get_db)]
) -> Me:
    email = body.email.lower()
    if await db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "An account with this email already exists")
    family = Family()
    db.add(family)
    await db.flush()
    user = User(
        email=email,
        password_hash=hash_password(body.password),
        role="guardian",
        family_id=family.id,
    )
    db.add(user)
    await db.flush()
    if body.onboarding:
        db.add(OnboardingDraft(guardian_user_id=user.id, family_id=family.id))
    await db.commit()
    set_session(response, user.id, "guardian", family.id, settings.session_hours)
    return Me(
        role="guardian",
        user_id=user.id,
        family_id=family.id,
        student_id=None,
        consent_current=False,
        onboarding_required=body.onboarding,
    )


@router.post("/login")
async def login(
    body: Credentials,
    request: Request,
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> Me:
    email = body.email.lower()
    # Per email: the client IP isn't trustworthy behind the proxy (ADR-0011). A known email can
    # be locked out for 15 minutes by someone guessing; accepted risk (threat model T-3).
    key = f"login_fail:{email}"
    if int(await redis.get(key) or 0) >= LOGIN_MAX_FAILURES:
        raise HTTPException(429, "Too many failed sign-in attempts. Try again in 15 minutes.")
    user = await db.scalar(select(User).where(User.email == email))
    if (
        user is None
        or demo_login_disabled(settings, user.id)
        or not verify_password(user.password_hash, body.password)
    ):
        await redis.incr(key)
        await redis.expire(key, LOGIN_WINDOW_S)
        raise HTTPException(401, "Email or password is incorrect")
    await redis.delete(key)
    role: Literal["guardian", "reviewer", "admin"] = user.role  # type: ignore[assignment]
    set_session(response, user.id, role, user.family_id, settings.session_hours)
    consent = await consent_current(db, user.family_id) if user.family_id else None
    return Me(
        role=role,
        user_id=user.id,
        family_id=user.family_id,
        student_id=None,
        consent_current=consent,
        onboarding_required=await onboarding_required(db, user.id) if role == "guardian" else False,
    )


@router.post("/child-login")
async def child_login(
    body: ChildCredentials,
    response: Response,
    db: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> Me:
    """ADR-0012 (amends AUTH-03): a child signs in with the username and password their guardian
    set. Gives the same student-scoped session kid mode used to. Needs the family's current
    consent (AUTH-06)."""
    key = f"child_login_fail:{body.username}"
    if int(await redis.get(key) or 0) >= LOGIN_MAX_FAILURES:
        raise HTTPException(429, "Too many failed sign-in attempts. Try again in 15 minutes.")
    student = await db.scalar(select(Student).where(Student.username == body.username))
    if (
        student is None
        or demo_login_disabled(settings, student.id)
        or student.password_hash is None
        or not verify_password(student.password_hash, body.password)
    ):
        await redis.incr(key)
        await redis.expire(key, LOGIN_WINDOW_S)
        raise HTTPException(401, "Username or password is incorrect")
    await redis.delete(key)
    if not await consent_current(db, student.family_id):
        raise HTTPException(
            403, "Your parent or guardian needs to accept the consent before you can sign in."
        )
    set_session(
        response,
        student.id,
        "student",
        student.family_id,
        settings.student_session_hours,
        ver=student.session_epoch,
    )
    return Me(
        role="student",
        user_id=None,
        family_id=student.family_id,
        student_id=student.id,
        student_display_name=student.display_name,
    )


@router.post("/logout", status_code=204)
async def logout(
    request: Request, response: Response, redis: Annotated[Redis, Depends(get_redis)]
) -> None:
    """Clears the cookies and revokes the token itself, so a copied cookie stops working too."""
    token = request.cookies.get(SESSION_COOKIE)
    claims = decode(token) if token else None
    if claims is not None:
        ttl = claims.exp - int(time.time())
        if ttl > 0:
            await redis.set(REVOKED.format(jti=claims.jti), "1", ex=ttl)
    clear_session(response)


@router.get("/me")
async def me(
    principal: Annotated[Principal, Depends(require("guardian", "student", "reviewer", "admin"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Me:
    out = Me(
        role=principal.role,
        user_id=principal.user_id,
        family_id=principal.family_id,
        student_id=principal.student_id,
        demo_read_only=demo_staff_read_only(settings, principal.user_id),
    )
    if principal.role == "guardian" and principal.family_id:
        out.consent_current = await consent_current(db, principal.family_id)
        out.onboarding_required = await onboarding_required(db, principal.user_id)
    if principal.role == "student":
        student = await db.scalar(students_query(principal))
        if student is None:  # profile deleted, or its password reset, while signed in
            raise HTTPException(401, "Session ended")
        out.student_display_name = student.display_name
    return out
