from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import audit
from app.authz import Principal, family_id_of, require
from app.consent import CONSENT_TEXT, CONSENT_VERSION
from app.deps import get_db
from app.models import Consent
from app.ratelimit import throttle

router = APIRouter(
    prefix="/api/consent", tags=["consent"], dependencies=[Depends(throttle("consent", 30))]
)


class ConsentText(BaseModel):
    version: str
    text: str


class Accept(BaseModel):
    version: str


@router.get("/current")
async def current() -> ConsentText:
    return ConsentText(version=CONSENT_VERSION, text=CONSENT_TEXT)


@router.post("", status_code=201)
async def accept(
    body: Accept,
    principal: Annotated[Principal, Depends(require("guardian"))],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> ConsentText:
    if body.version != CONSENT_VERSION:
        raise HTTPException(409, {"error": "stale_consent_version", "current": CONSENT_VERSION})
    family_id = family_id_of(principal)
    exists = await db.scalar(
        select(Consent.id).where(Consent.family_id == family_id, Consent.version == body.version)
    )
    if not exists:
        assert principal.user_id is not None
        db.add(
            Consent(family_id=family_id, guardian_user_id=principal.user_id, version=body.version)
        )
        audit(
            db, principal, "consent.accepted", "family", str(family_id), {"version": body.version}
        )
        await db.commit()
    return ConsentText(version=CONSENT_VERSION, text=CONSENT_TEXT)
