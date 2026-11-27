"""ENG-04 evidence on attempts (hints used, independent) and ENG-07 spaced-revision schedule.

Revision ID: 0005
Revises: 0004
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

NOW = sa.text("now()")


def upgrade() -> None:
    op.add_column(
        "attempts", sa.Column("hints_used", sa.Integer, nullable=False, server_default="0")
    )
    op.add_column(
        "attempts", sa.Column("independent", sa.Boolean, nullable=False, server_default="false")
    )
    op.create_table(
        "revision_items",
        sa.Column(
            "student_id", UUID, sa.ForeignKey("students.id", ondelete="CASCADE"), primary_key=True
        ),
        sa.Column(
            "objective_id",
            sa.String(120),
            sa.ForeignKey("objectives.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("step", sa.Integer, nullable=False, server_default="0"),
        sa.Column("due_at", sa.DateTime(timezone=True)),  # NULL: every interval is done
        sa.Column("last_reviewed_at", sa.DateTime(timezone=True)),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
        sa.CheckConstraint("step >= 0", name="revision_items_step"),
    )
    op.create_index("ix_revision_items_due", "revision_items", ["due_at"])


def downgrade() -> None:
    op.drop_table("revision_items")
    op.drop_column("attempts", "independent")
    op.drop_column("attempts", "hints_used")
