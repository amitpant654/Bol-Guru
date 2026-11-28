"""Children sign in with their own username and password (ADR-0012; amends AUTH-03).

Revision ID: 0008
Revises: 0007
"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("students", sa.Column("username", sa.String(32), unique=True))
    op.add_column("students", sa.Column("password_hash", sa.Text))
    op.add_column(
        "students", sa.Column("session_epoch", sa.Integer, nullable=False, server_default="0")
    )
    op.create_check_constraint(
        "students_username_shape", "students", "username ~ '^[a-z0-9][a-z0-9._-]{2,31}$'"
    )


def downgrade() -> None:
    op.drop_constraint("students_username_shape", "students")
    op.drop_column("students", "session_epoch")
    op.drop_column("students", "password_hash")
    op.drop_column("students", "username")
