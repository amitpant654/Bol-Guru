"""Lesson sessions (engine checkpoints, voice call ids, metrics) and graded attempts.

ENG-05: attempts are idempotent on UNIQUE(session_id, attempt_key); checkpoints are the
session's `state` with an integer `state_version` written with optimistic concurrency.

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

NOW = sa.text("now()")


def upgrade() -> None:
    op.create_table(
        "lesson_sessions",
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "student_id", UUID, sa.ForeignKey("students.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "family_id", UUID, sa.ForeignKey("families.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "lesson_id",
            sa.String(140),
            sa.ForeignKey("lessons.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("mode", sa.String(8), nullable=False),
        sa.Column("locale", sa.String(16), nullable=False),
        sa.Column("status", sa.String(8), nullable=False, server_default="active"),
        sa.Column("call_id", sa.String(128), unique=True),
        sa.Column("state", JSONB, nullable=False),
        sa.Column("state_version", sa.Integer, nullable=False, server_default="1"),
        sa.Column("metrics", JSONB, nullable=False, server_default="{}"),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("mode IN ('text', 'voice')", name="lesson_sessions_mode"),
        sa.CheckConstraint(
            "status IN ('active', 'paused', 'ended')", name="lesson_sessions_status"
        ),
    )
    op.create_index("ix_lesson_sessions_student", "lesson_sessions", ["student_id", "lesson_id"])
    op.create_table(
        "attempts",
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "session_id",
            UUID,
            sa.ForeignKey("lesson_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "student_id", UUID, sa.ForeignKey("students.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("question_id", sa.String(160), nullable=False),
        sa.Column("attempt_key", sa.String(200), nullable=False),
        sa.Column("purpose", sa.String(16), nullable=False),
        sa.Column("answer_source", sa.String(16), nullable=False),
        sa.Column("answer_text", sa.Text),
        sa.Column("parsed", JSONB, nullable=False, server_default="{}"),
        sa.Column("verdict", sa.String(24), nullable=False),
        sa.Column("misconception_tag", sa.String(64)),
        sa.Column("grader", sa.String(16), nullable=False),
        sa.Column("grader_model", sa.String(64)),
        sa.Column("rubric_version", sa.Integer),
        sa.Column("confidence", sa.Float),
        sa.Column("evidence", JSONB, nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.UniqueConstraint("session_id", "attempt_key", name="attempts_idempotency"),
        sa.CheckConstraint(
            "verdict IN ('correct', 'incorrect', 'partial', 'needs_confirmation', 'ungraded')",
            name="attempts_verdict",
        ),
        sa.CheckConstraint(
            "grader IN ('deterministic', 'rubric_model', 'none')", name="attempts_grader"
        ),
        sa.CheckConstraint("answer_source IN ('transcript', 'typed')", name="attempts_source"),
    )
    op.create_index("ix_attempts_student", "attempts", ["student_id", "question_id"])


def downgrade() -> None:
    op.drop_table("attempts")
    op.drop_table("lesson_sessions")
