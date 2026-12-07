"""Track only demo-created documents for safe owner-scoped removal."""
from alembic import op
import sqlalchemy as sa
revision = '0009_demo_documents'
down_revision = '0008_document_upload_hash'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('demo_documents',
        sa.Column('document_id', sa.Uuid(), sa.ForeignKey('documents.id', ondelete='CASCADE'), primary_key=True),
        sa.Column('owner_id', sa.String(64), nullable=False),
        sa.Column('demo_key', sa.String(100), nullable=False),
        sa.UniqueConstraint('owner_id', 'demo_key', name='uq_demo_owner_key'))
    op.create_index('ix_demo_documents_owner_id', 'demo_documents', ['owner_id'])


def downgrade() -> None:
    op.drop_index('ix_demo_documents_owner_id', table_name='demo_documents')
    op.drop_table('demo_documents')
