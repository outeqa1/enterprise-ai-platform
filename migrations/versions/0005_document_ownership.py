"""Add explicit document ownership without assigning legacy records."""

from alembic import op
import sqlalchemy as sa

revision = "0005_document_ownership"
down_revision = "0004_agent_security"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("owner_id", sa.String(64), nullable=True))
    op.create_index("ix_documents_owner_id", "documents", ["owner_id"])


def downgrade() -> None:
    op.drop_index("ix_documents_owner_id", table_name="documents")
    op.drop_column("documents", "owner_id")
