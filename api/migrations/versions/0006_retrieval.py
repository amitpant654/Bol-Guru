"""Retrieval for doubts (ADR-0008): full-text search over every locale variant, optional
embeddings (pgvector, text-embedding-3-small = 1536 dims), and the gap log.

`search` is generated from the variant body with jsonb_to_tsvector(regconfig, ...), which is
IMMUTABLE on PostgreSQL 18 (docs/research/openai-realtime.md §J); hi-IN uses the 'simple'
configuration (no Hindi stemmer ships with PostgreSQL).

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

NOW = sa.text("now()")
SEARCH = (
    "jsonb_to_tsvector(CASE WHEN locale = 'hi-IN' THEN 'simple'::regconfig "
    "ELSE 'english'::regconfig END, body, '[\"string\"]')"
)


def upgrade() -> None:
    op.execute(
        "ALTER TABLE content_variants ADD COLUMN search tsvector "
        f"GENERATED ALWAYS AS ({SEARCH}) STORED"
    )
    op.create_index(
        "ix_content_variants_search", "content_variants", ["search"], postgresql_using="gin"
    )
    op.execute("ALTER TABLE content_variants ADD COLUMN embedding vector(1536)")
    op.add_column("content_variants", sa.Column("embedding_model", sa.String(64)))
    op.create_table(
        "doubt_gaps",
        sa.Column("id", UUID, primary_key=True),
        sa.Column(
            "student_id", UUID, sa.ForeignKey("students.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("session_id", UUID, sa.ForeignKey("lesson_sessions.id", ondelete="SET NULL")),
        sa.Column("subject", sa.String(16)),
        sa.Column("locale", sa.String(16), nullable=False),
        sa.Column("question_text", sa.Text, nullable=False),  # owner decision 2026-11-28
        sa.Column("best_score", sa.Float),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=NOW, nullable=False),
    )
    op.create_index("ix_doubt_gaps_created", "doubt_gaps", ["created_at"])


def downgrade() -> None:
    op.drop_table("doubt_gaps")
    op.drop_column("content_variants", "embedding_model")
    op.drop_column("content_variants", "embedding")
    op.drop_index("ix_content_variants_search", "content_variants")
    op.drop_column("content_variants", "search")
