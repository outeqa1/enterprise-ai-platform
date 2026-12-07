"""Owner-safe PostgreSQL persistence for the official A2A task store."""

from a2a.server.context import ServerCallContext
from a2a.server.tasks.database_task_store import DatabaseTaskStore
from a2a.types import Task
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy import or_

TERMINAL_STATES = ("TASK_STATE_COMPLETED", "TASK_STATE_CANCELED", "TASK_STATE_FAILED", "TASK_STATE_REJECTED")


class OwnerSafeTaskStore(DatabaseTaskStore):
    async def save(self, task: Task, context: ServerCallContext) -> None:
        await self._ensure_initialized()
        owner = self.owner_resolver(context)
        if not context.user.is_authenticated or not owner:
            raise PermissionError("An authenticated owner is required")
        entity = self._to_orm(task, owner)
        table = self.task_model.__table__
        values = {column.name: getattr(entity, column.key) for column in table.columns if column.name != "metadata"}
        values["metadata"] = entity.task_metadata
        statement = insert(table).values(**values)
        updates = {column.name: getattr(statement.excluded, column.name)
                   for column in table.columns if column.name not in {"id", "owner"}}
        current_state = table.c.status["state"].as_string()
        incoming_state = statement.excluded.status["state"].as_string()
        statement = statement.on_conflict_do_update(index_elements=[table.c.id], set_=updates,
                                                    where=(table.c.owner == owner) &
                                                    or_(current_state.not_in(TERMINAL_STATES), current_state == incoming_state)).returning(table.c.id)
        async with self.async_session_maker.begin() as session:
            if (await session.execute(statement)).scalar_one_or_none() is None:
                raise PermissionError("Task belongs to another owner or is already terminal")
