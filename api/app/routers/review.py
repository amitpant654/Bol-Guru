"""Reviewer workflow (CONTENT-04): list variants by status, compare locales, approve or reject.
Every decision is audit-logged. Decisions can be revised; each revision is logged too."""

import uuid
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import audit
from app.authz import Principal, require
from app.deps import get_db
from app.models import AuditLog, ContentItem, ContentVariant, Objective
from app.ratelimit import throttle

router = APIRouter(
    prefix="/api/review", tags=["review"], dependencies=[Depends(throttle("review", 300))]
)
Reviewer = Annotated[Principal, Depends(require("reviewer", "admin"))]
Db = Annotated[AsyncSession, Depends(get_db)]
Status = Literal["draft", "in_review", "approved", "rejected"]


class VariantRow(BaseModel):
    item_id: str
    objective_id: str
    kind: str
    locale: str
    review_status: str
    needs_native_review: bool
    preview: str


class VariantDetail(BaseModel):
    locale: str
    body: dict[str, Any]
    review_status: str
    needs_native_review: bool
    reviewed_by: uuid.UUID | None
    reviewed_at: datetime | None
    review_note: str | None


class AuditRow(BaseModel):
    at: datetime
    actor_role: str
    action: str
    details: dict[str, Any]


class ItemDetail(BaseModel):
    id: str
    objective_id: str
    objective_titles: dict[str, str]
    kind: str
    structure: dict[str, Any]
    rights: str
    provenance: dict[str, Any]
    variants: list[VariantDetail]
    history: list[AuditRow]


class Decision(BaseModel):
    decision: Literal["approve", "reject"]
    note: str | None = Field(default=None, max_length=1000)


def _preview(body: dict[str, Any]) -> str:
    for key in ("prompt", "text", "problem", "description", "title"):
        if isinstance(body.get(key), str):
            return str(body[key])[:140]
    return ""


@router.get("/items")
async def list_items(
    principal: Reviewer,
    db: Db,
    status: Status | None = None,
    locale: str | None = None,
    kind: str | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 200,
) -> list[VariantRow]:
    stmt = select(ContentItem, ContentVariant).join(
        ContentVariant, ContentVariant.item_id == ContentItem.id
    )
    if status:
        stmt = stmt.where(ContentVariant.review_status == status)
    if locale:
        stmt = stmt.where(ContentVariant.locale == locale)
    if kind:
        stmt = stmt.where(ContentItem.kind == kind)
    stmt = stmt.order_by(ContentItem.objective_id, ContentItem.id, ContentVariant.locale).limit(
        limit
    )
    return [
        VariantRow(
            item_id=i.id,
            objective_id=i.objective_id,
            kind=i.kind,
            locale=v.locale,
            review_status=v.review_status,
            needs_native_review=v.needs_native_review,
            preview=_preview(v.body),
        )
        for i, v in (await db.execute(stmt))
    ]


@router.get("/items/{item_id}")
async def get_item(item_id: str, principal: Reviewer, db: Db) -> ItemDetail:
    item = await db.get(ContentItem, item_id)
    if item is None:
        raise HTTPException(404, "Not found")
    objective = await db.get(Objective, item.objective_id)
    variants = (
        await db.scalars(
            select(ContentVariant)
            .where(ContentVariant.item_id == item_id)
            .order_by(ContentVariant.locale)
        )
    ).all()
    history = (
        await db.scalars(
            select(AuditLog)
            .where(AuditLog.entity_type == "content_item", AuditLog.entity_id == item_id)
            .order_by(AuditLog.at.desc())
            .limit(50)
        )
    ).all()
    return ItemDetail(
        id=item.id,
        objective_id=item.objective_id,
        objective_titles=objective.titles if objective else {},
        kind=item.kind,
        structure=item.structure,
        rights=item.rights,
        provenance=item.provenance,
        variants=[
            VariantDetail(
                locale=v.locale,
                body=v.body,
                review_status=v.review_status,
                needs_native_review=v.needs_native_review,
                reviewed_by=v.reviewed_by,
                reviewed_at=v.reviewed_at,
                review_note=v.review_note,
            )
            for v in variants
        ],
        history=[
            AuditRow(at=h.at, actor_role=h.actor_role, action=h.action, details=h.details)
            for h in history
        ],
    )


@router.post("/items/{item_id}/variants/{locale}/decision")
async def decide(
    item_id: str, locale: str, body: Decision, principal: Reviewer, db: Db
) -> VariantDetail:
    variant = await db.get(ContentVariant, (item_id, locale))
    if variant is None:
        raise HTTPException(404, "Not found")
    previous = variant.review_status
    variant.review_status = "approved" if body.decision == "approve" else "rejected"
    variant.reviewed_by = principal.user_id
    variant.reviewed_at = datetime.now(UTC)
    variant.review_note = body.note
    audit(
        db,
        principal,
        f"content.{variant.review_status}",
        "content_item",
        item_id,
        {
            "locale": locale,
            "from": previous,
            "to": variant.review_status,
            "body_hash": variant.body_hash,
        },
    )
    await db.commit()
    return VariantDetail(
        locale=variant.locale,
        body=variant.body,
        review_status=variant.review_status,
        needs_native_review=variant.needs_native_review,
        reviewed_by=variant.reviewed_by,
        reviewed_at=variant.reviewed_at,
        review_note=variant.review_note,
    )
