"""enable pgvector

Revision ID: 39d3454cf216
Revises: None
Create Date: 2026-12-09 15:04:16.230897
"""

from collections.abc import Sequence

from alembic import op

revision: str = "39d3454cf216"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Enable the pgvector extension, which embedding columns need."""
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")


def downgrade() -> None:
    """Remove the pgvector extension."""
    op.execute("DROP EXTENSION IF EXISTS vector")
