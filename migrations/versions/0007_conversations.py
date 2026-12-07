"""Store user-owned conversations and their messages."""
from alembic import op
import sqlalchemy as sa

revision = "0007_conversations"
down_revision = "0006_a2a_tasks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table('conversations', sa.Column('id', sa.Uuid(), primary_key=True), sa.Column('owner_id', sa.String(64), nullable=False), sa.Column('title', sa.String(200), nullable=False), sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_index('ix_conversations_owner_id', 'conversations', ['owner_id'])
    op.create_table('conversation_messages', sa.Column('id', sa.Uuid(), primary_key=True), sa.Column('conversation_id', sa.Uuid(), sa.ForeignKey('conversations.id', ondelete='CASCADE'), nullable=False), sa.Column('role', sa.String(16), nullable=False), sa.Column('content', sa.Text(), nullable=False), sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_index('ix_conversation_messages_conversation_id', 'conversation_messages', ['conversation_id'])


def downgrade() -> None:
    op.drop_table('conversation_messages')
    op.drop_table('conversations')
