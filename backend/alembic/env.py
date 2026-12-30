from sqlalchemy import create_engine

from alembic import context
from app.core.config import get_settings
from app.db.models import Base

target_metadata = Base.metadata
# Tables owned by langgraph-checkpoint-postgres are not part of our metadata.
EXTERNAL = {"checkpoints", "checkpoint_blobs", "checkpoint_writes", "checkpoint_migrations"}


def include_object(obj, name, type_, reflected, compare_to):
    return not (type_ == "table" and name in EXTERNAL)


def run() -> None:
    engine = create_engine(get_settings().database_url)
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata, include_object=include_object)
        with context.begin_transaction():
            context.run_migrations()


run()
