"""Chapter-based content authoring for reviewers and admins."""

import asyncio
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text

from app.audit import audit
from app.config import settings
from app.content.loader import CONTAINER_OF, _validators
from app.content.serve import supported_locales
from app.models import Chapter, ContentItem, ContentVariant, Objective, Textbook, Topic
from app.routers.review import Db, Reviewer, Status, get_item
from app.seed import body_hash

router = APIRouter()


@router.get("/chapters")
async def chapters(
    principal: Reviewer,
    db: Db,
    grade: int | None = None,
    subject: str | None = None,
    status: Status | None = None,
) -> list[dict[str, Any]]:
    stmt = (
        select(Chapter, Textbook, Objective, ContentItem, ContentVariant)
        .join(Textbook, Textbook.id == Chapter.textbook_id)
        .join(Topic, Topic.chapter_id == Chapter.id)
        .join(Objective, Objective.topic_id == Topic.id)
        .outerjoin(ContentItem, ContentItem.objective_id == Objective.id)
        .outerjoin(ContentVariant, ContentVariant.item_id == ContentItem.id)
        .order_by(
            Textbook.grade_id,
            Textbook.subject_id,
            Chapter.number,
            Objective.position,
            ContentItem.position,
            ContentVariant.locale,
        )
    )
    if grade is not None:
        stmt = stmt.where(Textbook.grade_id == grade)
    if subject:
        stmt = stmt.where(Textbook.subject_id == subject)
    groups: dict[str, dict[str, Any]] = {}
    for chapter, book, objective, item, variant in await db.execute(stmt):
        group = groups.setdefault(
            chapter.id,
            {
                "id": chapter.id,
                "title": chapter.title,
                "number": chapter.number,
                "grade": book.grade_id,
                "subject": book.subject_id,
                "textbook": book.title,
                "objectives": {},
                "items": {},
            },
        )
        group["objectives"][objective.id] = {"id": objective.id, "titles": objective.titles}
        if item is None:
            continue
        entry = group["items"].setdefault(
            item.id,
            {
                "id": item.id,
                "objective_id": objective.id,
                "kind": item.kind,
                "variants": [],
            },
        )
        if variant is not None:
            entry["variants"].append(
                {
                    "locale": variant.locale,
                    "status": variant.review_status,
                    "title": variant.body.get("title")
                    or variant.body.get("prompt")
                    or variant.body.get("problem")
                    or variant.body.get("text", ""),
                }
            )
    result = []
    for group in groups.values():
        group["objectives"] = list(group["objectives"].values())
        group["items"] = [
            i
            for i in group["items"].values()
            if not status or any(v["status"] == status for v in i["variants"])
        ]
        if not status or group["items"]:
            result.append(group)
    return result


class ContentWrite(BaseModel):
    structure: dict[str, Any]
    variants: dict[str, dict[str, Any]] = Field(min_length=1, max_length=4)
    expected_version: int | None = None


class ContentCreate(ContentWrite):
    objective_id: str = Field(max_length=120)
    kind: str = Field(max_length=32)


async def validate_content(db: Db, item_id: str, kind: str, body: ContentWrite) -> None:
    locales = await supported_locales(db)
    if set(body.variants) - set(locales):
        raise HTTPException(422, "Choose a supported content language")
    for locale, variant in body.variants.items():
        if locale.startswith("hi"):
            variant["needs_native_review"] = True
    validator = _validators(Path(settings.content_dir) / "schema")["objective"].evolve(
        schema={"$ref": "objective.schema.json#/$defs/item"}
    )
    data = {"id": item_id, "kind": kind, "structure": body.structure, "locales": body.variants}
    errors = list(validator.iter_errors(data))
    if errors:
        raise HTTPException(422, "Invalid content: " + errors[0].message[:250])
    illustration = body.structure.get("illustration")
    if illustration:
        exists = await asyncio.to_thread(
            lambda: any(Path(settings.content_dir).glob("**/illustrations/" + illustration["file"]))
        )
        if not exists:
            raise HTTPException(422, "The selected illustration does not exist")
        if any(
            not v.get("illustration_alt") or not v.get("caption") for v in body.variants.values()
        ):
            raise HTTPException(
                422, "Illustrated content needs a description and explanation caption"
            )
    for variant in body.variants.values():
        for key in ("text", "prompt", "problem"):
            if key in variant and not str(variant[key]).strip():
                raise HTTPException(422, f"{key.capitalize()} cannot be empty")
        if any(not str(step).strip() for step in variant.get("steps", [])):
            raise HTTPException(422, "Complete every teaching step before saving")
        if kind == "practice_question" and len(variant.get("hints", [])) < 3:
            raise HTTPException(422, "Practice questions need at least three hints")
        if body.structure.get("options") and len(variant.get("options", [])) != len(
            body.structure["options"]
        ):
            raise HTTPException(422, "Question options must match the answer options")


@router.post("/items", status_code=201)
async def create_content(body: ContentCreate, principal: Reviewer, db: Db) -> Any:
    objective = await db.get(Objective, body.objective_id)
    if objective is None:
        raise HTTPException(404, "Lesson not found")
    if body.kind not in CONTAINER_OF or body.kind in {"rubric", "revision_config"}:
        raise HTTPException(422, "Choose an explanation, example or question")
    item_id = f"{objective.id}.authored-{uuid.uuid4().hex[:12]}"
    await validate_content(db, item_id, body.kind, body)
    position = (
        await db.scalar(
            select(func.max(ContentItem.position)).where(ContentItem.objective_id == objective.id)
        )
    ) or 0
    container = CONTAINER_OF[body.kind]
    suffix = {"lesson": "lesson", "practice_set": "practice", "assessment": "assessment"}[container]
    if body.kind == "explanation_step":
        count = await db.scalar(
            select(func.count())
            .select_from(ContentItem)
            .where(ContentItem.objective_id == objective.id, ContentItem.kind == "explanation_step")
        )
        body.structure["order"] = (count or 0) + 1
    db.add(
        ContentItem(
            id=item_id,
            objective_id=objective.id,
            container=container,
            container_id=f"{objective.id}.{suffix}",
            kind=body.kind,
            position=position + 1,
            structure=body.structure,
            rights="original_authored",
            version=1,
            provenance={
                "author": "BoloGuru reviewer",
                "created": datetime.now(UTC).date().isoformat(),
                "sources_consulted": ["Reviewer-authored chapter content"],
            },
        )
    )
    await db.flush()
    for locale, variant in body.variants.items():
        variant = {k: v for k, v in variant.items() if k != "needs_native_review"}
        db.add(
            ContentVariant(
                item_id=item_id,
                locale=locale,
                body=variant,
                body_hash=body_hash(variant),
                review_status="draft",
                needs_native_review=locale.startswith("hi"),
            )
        )
    audit(
        db, principal, "content.created", "content_item", item_id, {"locales": list(body.variants)}
    )
    await db.commit()
    return await get_item(item_id, principal, db)


@router.patch("/items/{item_id}")
async def edit_content(item_id: str, body: ContentWrite, principal: Reviewer, db: Db) -> Any:
    item = await db.scalar(select(ContentItem).where(ContentItem.id == item_id).with_for_update())
    if item is None:
        raise HTTPException(404, "Content not found")
    if body.expected_version != item.version:
        raise HTTPException(409, "This content changed. Reload before saving your edits.")
    await validate_content(db, item_id, item.kind, body)
    structure_changed = item.structure != body.structure
    item.structure = body.structure
    item.version += 1
    variants = (
        await db.scalars(select(ContentVariant).where(ContentVariant.item_id == item_id))
    ).all()
    existing = {v.locale: v for v in variants}
    for locale, data in body.variants.items():
        data = {k: v for k, v in data.items() if k != "needs_native_review"}
        if locale not in existing:
            v = ContentVariant(
                item_id=item_id,
                locale=locale,
                body=data,
                body_hash=body_hash(data),
                review_status="draft",
                needs_native_review=locale.startswith("hi"),
            )
            db.add(v)
        else:
            v = existing[locale]
            if structure_changed or v.body != data:
                v.body, v.body_hash = data, body_hash(data)
                v.review_status, v.reviewed_at, v.reviewed_by, v.review_note = (
                    "draft",
                    None,
                    None,
                    None,
                )
                v.needs_native_review = locale.startswith("hi")
    if structure_changed:
        for v in variants:
            v.review_status, v.reviewed_at, v.reviewed_by, v.review_note = "draft", None, None, None
    await db.flush()
    await db.execute(
        text(
            "UPDATE content_variants SET embedding = NULL, embedding_model = NULL "
            "WHERE item_id = :id"
        ),
        {"id": item_id},
    )
    audit(
        db,
        principal,
        "content.edited",
        "content_item",
        item_id,
        {"locales": list(body.variants), "version": item.version},
    )
    await db.commit()
    return await get_item(item_id, principal, db)
