"""Curriculum hierarchy, content items and locale variants, language packs, progress tables.

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

NOW = sa.text("now()")
VERIFICATION = "verification_status IN ('verified', 'unverified')"
RIGHTS = "rights IN ('original_authored', 'licensed', 'metadata_only')"
KINDS = (
    "'explanation_step','worked_example','diagnostic_question','practice_question',"
    "'transfer_question','assessment_question','misconception','rubric','revision_config'"
)

# CUR-03: reject an edge whose prerequisite (transitively) already requires the objective.
CYCLE_FN = """
CREATE FUNCTION objective_prereq_no_cycle() RETURNS trigger AS $$
BEGIN
  IF NEW.objective_id = NEW.prerequisite_id OR EXISTS (
    WITH RECURSIVE reach(id) AS (
      SELECT prerequisite_id FROM objective_prerequisites WHERE objective_id = NEW.prerequisite_id
      UNION
      SELECT p.prerequisite_id FROM objective_prerequisites p JOIN reach r ON p.objective_id = r.id
    )
    SELECT 1 FROM reach WHERE id = NEW.objective_id
  ) THEN
    RAISE EXCEPTION 'prerequisite cycle: % -> %', NEW.objective_id, NEW.prerequisite_id
      USING ERRCODE = 'check_violation';
  END IF;
  RETURN NEW;
END $$ LANGUAGE plpgsql;
"""


def _version() -> sa.Column[int]:
    return sa.Column("version", sa.Integer, nullable=False, server_default="1")


def _verification() -> list[sa.Column[object]]:
    return [
        sa.Column("source_url", sa.Text),
        sa.Column("verification_status", sa.String(16), nullable=False),
        sa.Column("verified_at", sa.Date),
        sa.Column("verified_by", sa.Text),
    ]


def _owned(name: str) -> None:
    op.create_table(
        name,
        sa.Column("id", sa.String(140), primary_key=True),
        sa.Column(
            "objective_id",
            sa.String(120),
            sa.ForeignKey("objectives.id", ondelete="CASCADE"),
            nullable=False,
        ),
        _version(),
    )


def upgrade() -> None:
    op.create_table(
        "grades",
        sa.Column("id", sa.SmallInteger, primary_key=True),
        _version(),
        sa.CheckConstraint("id BETWEEN 4 AND 10", name="grades_range"),
    )
    op.create_table(
        "subjects",
        sa.Column("id", sa.String(16), primary_key=True),
        sa.Column("names", JSONB, nullable=False),
        _version(),
    )
    op.create_table(
        "textbooks",
        sa.Column("id", sa.String(120), primary_key=True),
        sa.Column("grade_id", sa.SmallInteger, sa.ForeignKey("grades.id"), nullable=False),
        sa.Column("subject_id", sa.String(16), sa.ForeignKey("subjects.id"), nullable=False),
        sa.Column("title", sa.Text),
        sa.Column("medium", sa.String(8), nullable=False),
        sa.Column("edition", sa.Text),
        sa.Column("ncert_code", sa.String(16)),
        *_verification(),
        _version(),
        sa.CheckConstraint(VERIFICATION, name="textbooks_verification"),
    )
    op.create_table(
        "chapters",
        sa.Column("id", sa.String(120), primary_key=True),
        sa.Column(
            "textbook_id",
            sa.String(120),
            sa.ForeignKey("textbooks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("number", sa.SmallInteger),
        sa.Column("title", sa.Text),
        *_verification(),
        _version(),
        sa.CheckConstraint(VERIFICATION, name="chapters_verification"),
    )
    op.create_table(
        "topics",
        sa.Column("id", sa.String(120), primary_key=True),
        sa.Column(
            "chapter_id",
            sa.String(120),
            sa.ForeignKey("chapters.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("titles", JSONB, nullable=False),
        sa.Column("position", sa.SmallInteger, nullable=False),
        _version(),
    )
    op.create_table(
        "objectives",
        sa.Column("id", sa.String(120), primary_key=True),
        sa.Column(
            "topic_id",
            sa.String(120),
            sa.ForeignKey("topics.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("titles", JSONB, nullable=False),
        sa.Column("position", sa.SmallInteger, nullable=False),
        sa.Column("entry_point", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("mastery", JSONB, nullable=False),
        sa.Column("rights", sa.String(24), nullable=False),
        sa.Column("provenance", JSONB, nullable=False),
        _version(),
        sa.CheckConstraint(RIGHTS, name="objectives_rights"),
    )
    op.create_table(
        "objective_prerequisites",
        sa.Column(
            "objective_id",
            sa.String(120),
            sa.ForeignKey("objectives.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "prerequisite_id",
            sa.String(120),
            sa.ForeignKey("objectives.id", ondelete="CASCADE"),
            primary_key=True,
        ),
    )
    op.execute(CYCLE_FN)
    op.execute(
        "CREATE TRIGGER objective_prereq_no_cycle BEFORE INSERT OR UPDATE "
        "ON objective_prerequisites FOR EACH ROW EXECUTE FUNCTION objective_prereq_no_cycle()"
    )
    for name in ("lessons", "practice_sets", "assessments"):
        _owned(name)
    op.create_table(
        "content_items",
        sa.Column("id", sa.String(160), primary_key=True),
        sa.Column(
            "objective_id",
            sa.String(120),
            sa.ForeignKey("objectives.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("container", sa.String(16), nullable=False),
        sa.Column("container_id", sa.String(140), nullable=False),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("position", sa.SmallInteger, nullable=False),
        sa.Column("structure", JSONB, nullable=False),
        sa.Column("rights", sa.String(24), nullable=False),
        sa.Column("provenance", JSONB, nullable=False),
        _version(),
        sa.CheckConstraint(RIGHTS, name="content_items_rights"),
        sa.CheckConstraint(f"kind IN ({KINDS})", name="content_items_kind"),
        sa.CheckConstraint(
            "container IN ('lesson','practice_set','assessment','objective')",
            name="content_items_container",
        ),
    )
    op.create_index("ix_content_items_objective", "content_items", ["objective_id"])
    op.create_table(
        "content_variants",
        sa.Column(
            "item_id",
            sa.String(160),
            sa.ForeignKey("content_items.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("locale", sa.String(16), primary_key=True),
        sa.Column("body", JSONB, nullable=False),
        sa.Column("body_hash", sa.String(64), nullable=False),
        sa.Column("review_status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("needs_native_review", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("reviewed_by", UUID),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.Column("review_note", sa.Text),
        sa.CheckConstraint(
            "review_status IN ('draft','in_review','approved','rejected')",
            name="content_variants_status",
        ),
    )
    op.create_index("ix_content_variants_status", "content_variants", ["review_status"])
    op.create_table(
        "language_packs",
        sa.Column("code", sa.String(16), primary_key=True),
        sa.Column("script", sa.String(8), nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("data", JSONB, nullable=False),
        sa.CheckConstraint("status IN ('supported','planned')", name="language_packs_status"),
    )
    for name, extra in (
        (
            "objective_completion",
            [
                sa.Column("blocks_completed", sa.Integer, nullable=False, server_default="0"),
                sa.Column("blocks_total", sa.Integer, nullable=False, server_default="0"),
            ],
        ),
        (
            "objective_mastery",
            [
                sa.Column("mastered", sa.Boolean, nullable=False, server_default=sa.false()),
                sa.Column("evidence", JSONB, nullable=False, server_default="{}"),
            ],
        ),
    ):
        op.create_table(
            name,
            sa.Column(
                "student_id",
                UUID,
                sa.ForeignKey("students.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            sa.Column(
                "objective_id",
                sa.String(120),
                sa.ForeignKey("objectives.id", ondelete="CASCADE"),
                primary_key=True,
            ),
            *extra,
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        )


def downgrade() -> None:
    for table in (
        "objective_mastery",
        "objective_completion",
        "language_packs",
        "content_variants",
        "content_items",
        "assessments",
        "practice_sets",
        "lessons",
        "objective_prerequisites",
        "objectives",
        "topics",
        "chapters",
        "textbooks",
        "subjects",
        "grades",
    ):
        op.drop_table(table)
    op.execute("DROP FUNCTION IF EXISTS objective_prereq_no_cycle()")
