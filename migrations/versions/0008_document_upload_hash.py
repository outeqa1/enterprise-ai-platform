"""Record uploaded file hashes without changing existing documents."""
from alembic import op
import sqlalchemy as sa

revision = '0008_document_upload_hash'
down_revision = '0007_conversations'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('documents', sa.Column('upload_sha256', sa.String(64), nullable=True))
    op.create_unique_constraint('uq_documents_owner_upload_sha256', 'documents', ['owner_id', 'upload_sha256'])


def downgrade() -> None:
    op.drop_constraint('uq_documents_owner_upload_sha256', 'documents', type_='unique')
    op.drop_column('documents', 'upload_sha256')
