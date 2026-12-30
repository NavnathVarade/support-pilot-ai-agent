"""LangGraph checkpoint tables (the `graph_checkpoints` requirement)

Revision ID: 0002
Revises: 0001
"""

from langgraph.checkpoint.postgres import PostgresSaver

from alembic import op
from app.db.session import psycopg_dsn

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # The library creates indexes CONCURRENTLY, which cannot run inside a transaction.
    with op.get_context().autocommit_block(), PostgresSaver.from_conn_string(psycopg_dsn()) as saver:
        saver.setup()


def downgrade() -> None:
    for table in ("checkpoint_writes", "checkpoint_blobs", "checkpoints", "checkpoint_migrations"):
        op.execute(f"DROP TABLE IF EXISTS {table}")
