"""Create page and chunk tables with pgvector embeddings."""

from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector

revision = "0002_rag"
down_revision = "0001_documents"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "source_pages", sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("document_id", sa.Uuid(), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("ordinal", sa.Integer(), nullable=False), sa.Column("page_number", sa.Integer()),
        sa.Column("text", sa.Text(), nullable=False), sa.UniqueConstraint("document_id", "ordinal"),
    )
    op.create_index("ix_source_pages_document_id", "source_pages", ["document_id"])
    op.create_table(
        "document_chunks", sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("document_id", sa.Uuid(), sa.ForeignKey("documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("page_number", sa.Integer()), sa.Column("text", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.Text(), nullable=False), sa.Column("embedding", Vector(384), nullable=False),
    )
    op.create_index("ix_document_chunks_document_id", "document_chunks", ["document_id"])


def downgrade() -> None:
    op.drop_table("document_chunks")
    op.drop_table("source_pages")
    # Do not drop the shared vector extension; other tables may use it.
