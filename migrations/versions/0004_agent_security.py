"""Add ownership for agent memories and runs."""

from alembic import op
import sqlalchemy as sa

revision = "0004_agent_security"
down_revision = "0003_agent_memory"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agent_memories", sa.Column("owner_id", sa.String(64), nullable=True))
    op.create_index("ix_agent_memories_owner_id", "agent_memories", ["owner_id"])
    op.create_table("agent_runs", sa.Column("id", sa.Uuid(), primary_key=True),
                    sa.Column("owner_id", sa.String(64), nullable=False),
                    sa.Column("status", sa.String(32), nullable=False))
    op.create_index("ix_agent_runs_owner_id", "agent_runs", ["owner_id"])


def downgrade() -> None:
    op.drop_table("agent_runs")
    op.drop_index("ix_agent_memories_owner_id", table_name="agent_memories")
    op.drop_column("agent_memories", "owner_id")
