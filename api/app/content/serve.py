"""Read side of authored content: supported locales and CONTENT_SERVE_MODE filtering.

CONTENT-03.
"""

from typing import Any

from pydantic import BaseModel
from sqlalchemy import case, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import ContentItem, ContentVariant, LanguagePack

DRAFT_BADGE = "Draft – not yet teacher-reviewed"

# Teaching order for previews: explain, show, then ask.
KIND_ORDER = [
    "explanation_step",
    "worked_example",
    "misconception",
    "diagnostic_question",
    "practice_question",
    "transfer_question",
    "assessment_question",
    "rubric",
]


async def supported_locales(db: AsyncSession) -> list[str]:
    rows = await db.scalars(
        select(LanguagePack.code)
        .where(LanguagePack.status == "supported")
        .order_by(LanguagePack.code)
    )
    return list(rows)


def allowed_statuses() -> list[str]:
    """Review statuses CONTENT_SERVE_MODE lets a student see. Rejected is never served."""
    if settings.content_serve_mode == "approved_only":
        return ["approved"]
    return ["approved", "draft", "in_review"]


class ServedItem(BaseModel):
    id: str
    kind: str
    position: int
    body: dict[str, Any]
    review_status: str
    is_draft: bool  # true => the UI must show DRAFT_BADGE


async def served_items(db: AsyncSession, objective_id: str, locale: str) -> list[ServedItem]:
    """Items of one objective in one locale, filtered by CONTENT_SERVE_MODE.

    approved_only serves only approved variants. allow_drafts also serves draft and in_review
    variants, flagged is_draft. Rejected variants are never served.
    """
    allowed = allowed_statuses()
    rows = await db.execute(
        select(ContentItem, ContentVariant)
        .join(ContentVariant, ContentVariant.item_id == ContentItem.id)
        .where(
            ContentItem.objective_id == objective_id,
            ContentVariant.locale == locale,
            ContentVariant.review_status.in_(allowed),
        )
        .order_by(
            case({k: i for i, k in enumerate(KIND_ORDER)}, value=ContentItem.kind, else_=99),
            ContentItem.position,
        )
    )
    return [
        ServedItem(
            id=item.id,
            kind=item.kind,
            position=item.position,
            body=variant.body,
            review_status=variant.review_status,
            is_draft=variant.review_status != "approved",
        )
        for item, variant in rows
    ]
