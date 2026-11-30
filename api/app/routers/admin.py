import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import audit
from app.authz import Principal, require
from app.config import settings
from app.demo import DEMO_USER_IDS, demo_staff_read_only
from app.deps import get_db
from app.models import AuditLog, User
from app.ratelimit import throttle
from app.security import Email, hash_password

router = APIRouter(
    prefix="/api/admin", tags=["admin"], dependencies=[Depends(throttle("admin", 300))]
)
Admin = Annotated[Principal, Depends(require("admin"))]
Db = Annotated[AsyncSession, Depends(get_db)]


class AuditOut(BaseModel):
    id: int
    at: datetime
    actor_user_id: uuid.UUID | None
    actor_role: str
    action: str
    entity_type: str
    entity_id: str
    details: dict[str, Any]


class NewStaff(BaseModel):
    email: Email
    password: str = Field(min_length=10, max_length=200)
    role: Literal["reviewer", "admin"]


@router.get("/audit")
async def audit_log(
    principal: Admin, db: Db, limit: Annotated[int, Query(ge=1, le=500)] = 100
) -> list[AuditOut]:
    stmt = select(AuditLog)
    if demo_staff_read_only(settings, principal.user_id):
        stmt = stmt.where(AuditLog.actor_user_id.in_(DEMO_USER_IDS))
    rows = (await db.scalars(stmt.order_by(AuditLog.id.desc()).limit(limit))).all()
    return [
        AuditOut(
            id=r.id,
            at=r.at,
            actor_user_id=r.actor_user_id,
            actor_role=r.actor_role,
            action=r.action,
            entity_type=r.entity_type,
            entity_id=r.entity_id,
            details=r.details,
        )
        for r in rows
    ]


@router.post("/users", status_code=201)
async def create_staff(body: NewStaff, principal: Admin, db: Db) -> dict[str, str]:
    email = body.email.lower()
    if await db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "An account with this email already exists")
    user = User(email=email, password_hash=hash_password(body.password), role=body.role)
    db.add(user)
    await db.flush()
    audit(db, principal, "user.created", "user", str(user.id), {"role": body.role})
    await db.commit()
    return {"id": str(user.id), "role": body.role}
