"""Optional subject priority for the Class 6 pilot."""
import sqlalchemy as sa
from alembic import op

revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("students", sa.Column("learning_priority", sa.String(16), nullable=True))


def downgrade() -> None:
    op.drop_column("students", "learning_priority")
