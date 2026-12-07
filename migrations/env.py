"""Run Alembic migrations asynchronously."""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy import MetaData
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import get_settings
from app.database import Base
from app import models  # noqa: F401: register the model in metadata
from app import demo_models  # noqa: F401: register demo ownership
from app.rag import models as rag_models  # noqa: F401: register RAG tables
from app.agents import models as agent_models  # noqa: F401: register agent memory
from app.llm import models as llm_models  # noqa: F401: register conversations
from a2a.server.models import TaskModel

config = context.config
if config.config_file_name:
    fileConfig(config.config_file_name)
protocol_metadata = MetaData()
TaskModel.__table__.to_metadata(protocol_metadata)
target_metadata = [Base.metadata, protocol_metadata]
CHECKPOINT_TABLES = {"checkpoint_migrations", "checkpoint_blobs", "checkpoints", "checkpoint_writes"}


def include_name(name, type_, parent_names):
    return not (type_ == "table" and name in CHECKPOINT_TABLES)


def run_migrations_offline() -> None:
    context.configure(url=get_settings().database_url, target_metadata=target_metadata, literal_binds=True, dialect_opts={"paramstyle": "named"})
    with context.begin_transaction():
        context.run_migrations()


def run_sync_migrations(connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True, include_name=include_name)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    engine = create_async_engine(get_settings().database_url, poolclass=pool.NullPool)
    async with engine.connect() as connection:
        await connection.run_sync(run_sync_migrations)
    await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_async_migrations())
