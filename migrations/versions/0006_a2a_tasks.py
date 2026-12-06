"""Persist A2A SDK tasks separately from LangGraph checkpoints."""

from alembic import op
import sqlalchemy as sa

revision = "0006_a2a_tasks"
down_revision = "0005_document_ownership"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "tasks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("context_id", sa.String(36), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("owner", sa.String(255)),
        sa.Column("last_updated", sa.DateTime()),
        sa.Column("status", sa.JSON(), nullable=False),
        sa.Column("artifacts", sa.JSON()),
        sa.Column("history", sa.JSON()),
        sa.Column("protocol_version", sa.String(16)),
        sa.Column("metadata", sa.JSON()),
    )
    op.create_index("ix_tasks_id", "tasks", ["id"])
    op.create_index("idx_tasks_owner_last_updated", "tasks", ["owner", "last_updated"])


def downgrade() -> None:
    op.drop_index("idx_tasks_owner_last_updated", table_name="tasks")
    op.drop_index("ix_tasks_id", table_name="tasks")
    op.drop_table("tasks")
