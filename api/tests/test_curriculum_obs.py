"""CUR-01 and OBS-04 checks that were only indirect before Phase 7."""

from pathlib import Path

import yaml
from sqlalchemy import func, inspect, select

from app.deps import SessionLocal, engine
from app.models import ContentItem, ContentVariant

LEVELS = (
    "grades",
    "subjects",
    "textbooks",
    "chapters",
    "topics",
    "objectives",
    "lessons",
    "practice_sets",
    "assessments",
    "content_items",
)


async def test_every_curriculum_level_has_a_version_and_blocks_share_ids_across_locales() -> None:
    async with engine.connect() as conn:
        columns = await conn.run_sync(
            lambda c: {t: {col["name"] for col in inspect(c).get_columns(t)} for t in LEVELS}
        )
    assert all("version" in cols for cols in columns.values()), columns
    async with SessionLocal() as db:
        locales_per_block = await db.execute(
            select(ContentItem.id, func.count(ContentVariant.locale))
            .join(ContentVariant, ContentVariant.item_id == ContentItem.id)
            .where(ContentItem.kind.in_(("explanation_step", "worked_example", "misconception")))
            .group_by(ContentItem.id)
        )
        counts = dict(locales_per_block.all())
    assert counts and all(n >= 2 for n in counts.values())  # one block id, en-IN and hi-IN


def test_audio_fixture_manifest_has_provenance_and_no_child_voices() -> None:
    manifest = yaml.safe_load(Path("/fixtures/audio/manifest.yaml").read_text())
    for field in ("model", "source", "disclosure", "licence", "generated_at"):
        assert manifest.get(field), field
    assert manifest["children_voices"] == "none"  # OBS-04: no children's voices, ever
    for clip in manifest["clips"]:
        assert {"id", "file"} <= set(clip)
        assert (Path("/fixtures/audio") / clip["file"]).exists(), clip["file"]
