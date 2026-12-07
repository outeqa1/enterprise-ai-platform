"""Authenticated local A2A worker using the official Python SDK."""

import asyncio
import logging
from contextlib import asynccontextmanager

from a2a.auth.user import User
from a2a.server.agent_execution import AgentExecutor, RequestContext
from a2a.server.context import ServerCallContext
from a2a.server.events import EventQueue
from a2a.server.request_handlers import DefaultRequestHandler
from a2a.server.routes import create_agent_card_routes, create_jsonrpc_routes
from a2a.server.routes.common import ServerCallContextBuilder
from a2a.server.tasks.task_store import TaskStore
from a2a.server.tasks.task_updater import TaskUpdater
from a2a.helpers import get_message_text
from a2a.types import AgentCapabilities, AgentCard, AgentInterface, AgentSkill, Part, Task, TaskState, TaskStatus, SecurityScheme, HTTPAuthSecurityScheme, SecurityRequirement
from fastapi import HTTPException
from sqlalchemy import text
from starlette.applications import Starlette
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.agents.auth import authenticate
from app.database import get_engine
from app.protocols.mcp_client import call_local_tool
from app.protocols.task_store import OwnerSafeTaskStore
from app.security import limiter
from app.config import get_settings

logger = logging.getLogger(__name__)


class Identity(User):
    def __init__(self, name: str):
        self.name = name

    @property
    def is_authenticated(self) -> bool:
        return True

    @property
    def user_name(self) -> str:
        return self.name


class ContextBuilder(ServerCallContextBuilder):
    def build(self, request: Request) -> ServerCallContext:
        return ServerCallContext(user=Identity(request.state.owner), state={"headers": dict(request.headers)})


class AuthenticationMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        try:
            request.state.owner = authenticate(request.headers.get("authorization"))
            limiter.check(request.state.owner, get_settings().request_limit_per_minute)
        except HTTPException as exc:
            return JSONResponse({"detail": exc.detail}, status_code=exc.status_code, headers=exc.headers)
        return await call_next(request)


class WordCountExecutor(AgentExecutor):
    def __init__(self, store: TaskStore):
        self.store = store
        self.local_leases: set[str] = set()

    @asynccontextmanager
    async def lease(self, task_id: str):
        if isinstance(self.store, OwnerSafeTaskStore):
            async with self.store.engine.connect() as connection:
                locked = await connection.scalar(text("SELECT pg_try_advisory_lock(hashtextextended(:task_id, 0))"), {"task_id": task_id})
                if not locked:
                    raise RuntimeError("Task is already running")
                try:
                    yield
                finally:
                    await connection.execute(text("SELECT pg_advisory_unlock(hashtextextended(:task_id, 0))"), {"task_id": task_id})
        else:
            if task_id in self.local_leases:
                raise RuntimeError("Task is already running")
            self.local_leases.add(task_id)
            try:
                yield
            finally:
                self.local_leases.discard(task_id)

    async def execute(self, context: RequestContext, event_queue: EventQueue) -> None:
        task_id, context_id = context.task_id, context.context_id
        if not task_id or not context_id or not context.message:
            raise ValueError("Missing task context")
        async with self.lease(task_id):
            await self.execute_leased(context, event_queue)

    async def execute_leased(self, context: RequestContext, event_queue: EventQueue) -> None:
        task_id, context_id = context.task_id, context.context_id
        previous = context.current_task
        if previous is not None and previous.history:
            value = get_message_text(previous.history[0])
            initial = Task()
            initial.CopyFrom(previous)
            initial.ClearField("artifacts")
        else:
            value = context.get_user_input()
            initial = Task(id=task_id, context_id=context_id,
                           status=TaskStatus(state=TaskState.TASK_STATE_SUBMITTED), history=[context.message])
        await event_queue.enqueue_event(initial)
        updater = TaskUpdater(event_queue, task_id, context_id)
        await updater.start_work()
        try:
            if len(value) > 2000:
                raise ValueError("Input too long")
            result = await asyncio.wait_for(call_local_tool("count_words", {"text": value}), timeout=35)
            await updater.add_artifact(parts=[Part(text=result.content[0].text)], name="word_count", last_chunk=True)
            await updater.complete()
            logger.info("A2A task completed task_id=%s", task_id)
        except Exception as exc:
            logger.warning("A2A task failed task_id=%s error=%s", task_id, type(exc).__name__)
            await updater.failed()

    async def cancel(self, context: RequestContext, event_queue: EventQueue) -> None:
        await TaskUpdater(event_queue, context.task_id or "", context.context_id or "").cancel()
        # The SDK consumes the cancellation queue after this method returns.
        if hasattr(event_queue, "close"):
            asyncio.create_task(event_queue.close())


def create_app(base_url: str = "http://127.0.0.1:41241", task_store: TaskStore | None = None) -> Starlette:
    card = AgentCard(name="Local word-count agent", description="Counts words through a local MCP tool.",
                     version="1.0.0", capabilities=AgentCapabilities(streaming=False),
                     security_schemes={"bearer": SecurityScheme(http_auth_security_scheme=HTTPAuthSecurityScheme(scheme="bearer"))},
                     security_requirements=[SecurityRequirement(schemes={"bearer": {}})],
                     default_input_modes=["text"], default_output_modes=["text"],
                     skills=[AgentSkill(id="count_words", name="Count words", description="Count words in English or Russian text.", tags=["text"])],
                     supported_interfaces=[AgentInterface(protocol_binding="JSONRPC", protocol_version="1.0", url=f"{base_url}/a2a/jsonrpc")])
    store = task_store or OwnerSafeTaskStore(get_engine(), create_table=False)
    handler = DefaultRequestHandler(agent_executor=WordCountExecutor(store), task_store=store, agent_card=card)
    routes = create_agent_card_routes(card) + create_jsonrpc_routes(handler, "/a2a/jsonrpc", context_builder=ContextBuilder())
    app = Starlette(routes=routes)
    app.add_middleware(AuthenticationMiddleware)
    return app


app = create_app()
