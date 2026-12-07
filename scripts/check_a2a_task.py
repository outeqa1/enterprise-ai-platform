"""Read an A2A task in a fresh process using a test database URL."""

import asyncio
import os
import sys

from a2a.server.context import ServerCallContext
from sqlalchemy.ext.asyncio import create_async_engine

from app.protocols.a2a_server import Identity
from app.protocols.task_store import OwnerSafeTaskStore


async def main() -> None:
    owner, task_id = sys.argv[1:3]
    engine = create_async_engine(os.environ["TEST_DATABASE_URL"])
    try:
        task = await OwnerSafeTaskStore(engine, create_table=False).get(task_id, ServerCallContext(user=Identity(owner)))
        if task is None:
            raise SystemExit("Task not found")
        print(task.artifacts[0].parts[0].text)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
