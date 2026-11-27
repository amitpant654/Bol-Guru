"""Auth, families, consent, synthetic student profiles, schedules and the audit log.

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, UUID

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

NOW = sa.text("now()")


def upgrade() -> None:
    op.create_table(
        "families",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
    )
    op.create_table(
        "users",
        sa.Column("id", UUID, primary_key=True),
        sa.Column("email", sa.String(320), nullable=False, unique=True),
        sa.Column("password_hash", sa.Text, nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("family_id", UUID, sa.ForeignKey("families.id", ondelete="CASCADE")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.CheckConstraint("role IN ('guardian', 'reviewer', 'admin')", name="users_role"),
        sa.CheckConstraint("email = lower(email)", name="users_email_lower"),
        # Only guardians belong to a family (AUTH-01, AUTH-04).
        sa.CheckConstraint(
            "(role = 'guardian') = (family_id IS NOT NULL)", name="users_family_for_guardians"
        ),
    )
    op.create_table(
        "consents",
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "family_id", UUID, sa.ForeignKey("families.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "guardian_user_id", UUID, sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("version", sa.String(32), nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.UniqueConstraint("family_id", "version", name="consents_family_version"),
    )
    op.create_table(
        "students",
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "family_id", UUID, sa.ForeignKey("families.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("display_name", sa.String(60), nullable=False),
        sa.Column("grade", sa.SmallInteger, nullable=False),
        sa.Column("subjects", ARRAY(sa.String(16)), nullable=False),
        sa.Column("preferred_locale", sa.String(16), nullable=False),
        sa.Column("goals", ARRAY(sa.Text), nullable=False, server_default="{}"),
        sa.Column("timezone", sa.String(64), nullable=False, server_default="Asia/Kolkata"),
        # SAFE-01: real child data is blocked until a compliance sign-off exists.
        sa.Column("synthetic", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.CheckConstraint("grade BETWEEN 4 AND 10", name="students_grade"),
        sa.CheckConstraint("synthetic", name="students_synthetic_only"),
        sa.CheckConstraint(
            "subjects <@ ARRAY['mathematics','english','science']::varchar[]",
            name="students_subjects",
        ),
    )
    op.create_index("ix_students_family", "students", ["family_id"])
    op.create_table(
        "schedule_slots",
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "student_id", UUID, sa.ForeignKey("students.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("weekday", sa.SmallInteger, nullable=False),
        sa.Column("local_start_time", sa.Time, nullable=False),
        sa.Column("duration_min", sa.SmallInteger, nullable=False),
        sa.Column("subject", sa.String(16), nullable=False),
        sa.CheckConstraint("weekday BETWEEN 0 AND 6", name="schedule_weekday"),
        sa.CheckConstraint("duration_min BETWEEN 5 AND 120", name="schedule_duration"),
    )
    op.create_index("ix_schedule_student", "schedule_slots", ["student_id"])
    op.create_table(
        "audit_log",
        sa.Column("id", sa.BigInteger, primary_key=True, autoincrement=True),
        sa.Column("at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.Column("actor_user_id", UUID),
        sa.Column("actor_role", sa.String(16), nullable=False),
        sa.Column("action", sa.String(64), nullable=False),
        sa.Column("entity_type", sa.String(32), nullable=False),
        sa.Column("entity_id", sa.String(160), nullable=False),
        sa.Column("details", JSONB, nullable=False, server_default="{}"),
    )
    op.create_index("ix_audit_at", "audit_log", ["at"])


def downgrade() -> None:
    for table in ("audit_log", "schedule_slots", "students", "consents", "users", "families"):
        op.drop_table(table)
