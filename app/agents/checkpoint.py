"""PostgreSQL checkpoints with restricted deserialization for the local graph."""

import json
import asyncio
from contextlib import asynccontextmanager

import ormsgpack
import psycopg
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.types import Interrupt

from app.agents.graph import build_graph
from app.config import get_settings


def restricted_hook(code: int, data: bytes):
    value = ormsgpack.unpackb(data, ext_hook=restricted_hook, option=ormsgpack.OPT_NON_STR_KEYS)
    if code == 2 and isinstance(value, (list, tuple)) and len(value) == 3:
        module, name, kwargs = value
        if module == "langgraph.types" and name == "Interrupt" and isinstance(kwargs, dict):
            if (set(kwargs) <= {"value", "resumable", "ns", "when", "id", "response_schema"}
                    and ("id" not in kwargs or isinstance(kwargs["id"], str))
                    and kwargs.get("response_schema") is None):
                return Interrupt(**kwargs)
    raise ValueError("Checkpoint contains a disallowed serialized object")


class RestrictedSerializer(JsonPlusSerializer):
    def __init__(self) -> None:
        super().__init__(pickle_fallback=False, __unpack_ext_hook__=restricted_hook)

    @staticmethod
    def _reject_constructor(value: dict):
        if isinstance(value, dict) and value.get("lc") == 2 and value.get("type") == "constructor":
            raise ValueError("Serialized constructors are not permitted")
        return value

    def loads(self, data: bytes):
        return json.loads(data, object_hook=self._reject_constructor)

    def loads_typed(self, data: tuple[str, bytes]):
        if data[0] == "json":
            return self.loads(data[1])
        return super().loads_typed(data)


@asynccontextmanager
async def persistent_graph():
    uri = get_settings().database_url.replace("postgresql+asyncpg://", "postgresql://", 1)
    async with AsyncPostgresSaver.from_conn_string(uri, serde=RestrictedSerializer()) as saver:
        # Serialize schema setup across workers and simultaneous first requests.
        async with await psycopg.AsyncConnection.connect(uri, autocommit=True) as setup_connection:
            for _ in range(600):
                cursor = await setup_connection.execute('SELECT pg_try_advisory_lock(%s)', (73142918,))
                if (await cursor.fetchone())[0]:
                    break
                await asyncio.sleep(0.1)
            else:
                raise TimeoutError('Checkpoint setup lock timed out')
            try:
                await saver.setup()
            finally:
                await setup_connection.execute('SELECT pg_advisory_unlock(%s)', (73142918,))
        yield build_graph(saver)
