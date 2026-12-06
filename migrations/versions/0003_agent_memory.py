"""Create explicitly saved long-term agent memory."""

from alembic import op
import sqlalchemy as sa

revision = "0003_agent_memory"
down_revision = "0002_rag"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table("agent_memories", sa.Column("id", sa.Uuid(), primary_key=True),
                    sa.Column("namespace", sa.String(64), nullable=False),
                    sa.Column("content", sa.Text(), nullable=False),
                    sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_index("ix_agent_memories_namespace", "agent_memories", ["namespace"])


def downgrade() -> None:
    op.drop_table("agent_memories")
