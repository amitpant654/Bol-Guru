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
from app.models import AuditLog, Chapter, ContentItem, ContentVariant, Objective, Textbook, Topic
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
    version: int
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
        version=item.version,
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


class ObjectiveReview(BaseModel):
    objective_id: str
    titles: dict[str, str]
    subject: str
    locale: str
    approved: int
    total: int
    ready: bool


@router.get("/objectives")
async def objective_reviews(principal: Reviewer, db: Db) -> list[ObjectiveReview]:
    rows = await db.execute(
        select(Objective, Textbook.subject_id, ContentItem.kind, ContentVariant)
        .select_from(Objective)
        .join(Topic, Topic.id == Objective.topic_id)
        .join(Chapter, Chapter.id == Topic.chapter_id)
        .join(Textbook, Textbook.id == Chapter.textbook_id)
        .join(ContentItem, ContentItem.objective_id == Objective.id)
        .join(ContentVariant, ContentVariant.item_id == ContentItem.id)
        .order_by(Textbook.subject_id, Objective.position, ContentItem.position)
    )
    groups: dict[tuple[str, str], ObjectiveReview] = {}
    kinds: dict[tuple[str, str], set[str]] = {}
    for objective, subject, kind, variant in rows:
        key = (objective.id, variant.locale)
        group = groups.setdefault(
            key,
            ObjectiveReview(
                objective_id=objective.id,
                titles=objective.titles,
                subject=subject,
                locale=variant.locale,
                approved=0,
                total=0,
                ready=False,
            ),
        )
        group.total += 1
        group.approved += variant.review_status == "approved"
        if variant.review_status == "approved":
            kinds.setdefault(key, set()).add(kind)
    required = {
        "diagnostic_question",
        "explanation_step",
        "worked_example",
        "practice_question",
        "transfer_question",
        "assessment_question",
        "rubric",
        "revision_config",
    }
    for key, group in groups.items():
        group.ready = group.total == group.approved and required <= kinds.get(key, set())
    return list(groups.values())


@router.get("/objectives/{objective_id}/preview")
async def objective_preview(objective_id: str, principal: Reviewer, db: Db) -> list[ItemDetail]:
    ids = await db.scalars(
        select(ContentItem.id)
        .where(ContentItem.objective_id == objective_id)
        .order_by(ContentItem.position, ContentItem.id)
    )
    return [await get_item(item_id, principal, db) for item_id in ids]


from app.routers.review_authoring import router as authoring_router  # noqa: E402

router.include_router(authoring_router)
