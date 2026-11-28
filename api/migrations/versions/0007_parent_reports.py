"""Phase 6 (ADR-0010): parent voice sessions, schedule-change previews, block views for
windowed completion, and schedule history (slot validity) for consistency over past windows.

Revision ID: 0007
Revises: 0006
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB, UUID

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

NOW = sa.text("now()")


def upgrade() -> None:
    op.add_column(
        "schedule_slots",
        sa.Column("valid_from", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
    )
    op.add_column("schedule_slots", sa.Column("valid_to", sa.DateTime(timezone=True)))
    op.execute(
        "UPDATE schedule_slots s SET valid_from = st.created_at "
        "FROM students st WHERE st.id = s.student_id"
    )
    op.create_index("ix_schedule_slots_student", "schedule_slots", ["student_id", "valid_to"])

    op.create_table(
        "block_views",
        sa.Column(
            "student_id", UUID, sa.ForeignKey("students.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column("block_id", sa.String(160), primary_key=True),
        sa.Column(
            "objective_id",
            sa.String(120),
            sa.ForeignKey("objectives.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("first_shown_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
    )

    op.create_table(
        "parent_sessions",
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "family_id", UUID, sa.ForeignKey("families.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "guardian_user_id", UUID, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("locale", sa.String(16), nullable=False),
        sa.Column("call_id", sa.String(128), unique=True),
        sa.Column("status", sa.String(8), nullable=False, server_default="active"),
        sa.Column("metrics", JSONB, nullable=False, server_default="{}"),
        sa.Column("started_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.CheckConstraint("status IN ('active','ended')", name="parent_sessions_status"),
    )

    op.create_table(
        "schedule_previews",
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "family_id", UUID, sa.ForeignKey("families.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "guardian_user_id", UUID, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "student_id", UUID, sa.ForeignKey("students.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "parent_session_id", UUID, sa.ForeignKey("parent_sessions.id", ondelete="SET NULL")
        ),
        sa.Column("change", JSONB, nullable=False),
        sa.Column("before", JSONB, nullable=False),
        sa.Column("after", JSONB, nullable=False),
        sa.Column("status", sa.String(12), nullable=False, server_default="pending"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True)),
        sa.Column("confirmed_via", sa.String(8)),
        sa.CheckConstraint(
            "status IN ('pending','confirmed','superseded','stale')",
            name="schedule_previews_status",
        ),
        sa.CheckConstraint(
            "confirmed_via IS NULL OR confirmed_via IN ('tap','voice')",
            name="schedule_previews_via",
        ),
    )
    op.create_index("ix_schedule_previews_student", "schedule_previews", ["student_id", "status"])


def downgrade() -> None:
    op.drop_table("schedule_previews")
    op.drop_table("parent_sessions")
    op.drop_table("block_views")
    op.drop_index("ix_schedule_slots_student", "schedule_slots")
    op.drop_column("schedule_slots", "valid_to")
    op.drop_column("schedule_slots", "valid_from")
