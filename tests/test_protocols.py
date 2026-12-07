"""Protocol integration tests that do not require a model download."""

import pytest
import json
import httpx
import os
import asyncio
import subprocess
import sys
from uuid import uuid4
from a2a.client import A2ACardResolver, ClientConfig, create_client
from a2a.types import GetTaskRequest, CancelTaskRequest, Task, TaskState, TaskStatus, SendMessageRequest, SendMessageConfiguration, Message, Part, Role
from a2a.server.context import ServerCallContext
from a2a.server.tasks.inmemory_task_store import InMemoryTaskStore
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import create_async_engine
from a2a.server.models import TaskModel

from app.config import get_settings
from app.protocols.a2a_client import delegate_count
from app.protocols.a2a_server import Identity, WordCountExecutor, create_app
from app.protocols.task_store import OwnerSafeTaskStore
from app.agents import graph as agent_graph

from app.protocols.mcp_client import call_local_tool, discover_local, read_local_examples


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_local_mcp_tool_and_allowlist():
    discovery = await discover_local()
    assert discovery == {"tools": ["count_words"], "resources": ["policy://tools"], "prompts": ["count_instruction"]}
    resource, prompt = await read_local_examples("Hello world")
    assert "count_words" in resource.contents[0].text
    assert "Hello world" in prompt.messages[0].content.text
    for text in ("A local document", "Локальный учебный документ"):
        result = await call_local_tool("count_words", {"text": text})
        assert not result.isError
        assert result.content[0].text == "3"
    with pytest.raises(ValueError, match="not allowed"):
        await call_local_tool("delete_document", {})
    with pytest.raises(ValueError, match="rejected"):
        await call_local_tool("count_words", {"text": "x" * 2001})


@pytest.mark.anyio
async def test_langgraph_uses_mcp(monkeypatch):
    async def decisions(schema, instruction, data):
        if schema is agent_graph.PlanDecision:
            return schema(plan="Count the input words.")
        return schema(acceptable=True, reason="Count returned.")
    monkeypatch.setattr(agent_graph, "structured_decision", decisions)
    graph = agent_graph.build_graph()
    for message in ("A local document", "Локальный учебный документ"):
        result = await graph.ainvoke({"request": message, "owner_id": "alice", "route": "tool", "require_approval": False, "steps": 0},
                                     {"configurable": {"thread_id": message}})
        assert result["status"] == "completed" and result["result"] == "3"


@pytest.mark.anyio
async def test_a2a_discovery_delegation_and_auth(monkeypatch):
    token = "a" * 40
    monkeypatch.setenv("AGENT_USERS_JSON", json.dumps({"alice": token, "bob": "b" * 40}))
    get_settings.cache_clear()
    try:
        app = create_app(task_store=InMemoryTaskStore())
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://127.0.0.1:41241") as client:
            assert (await client.get("/.well-known/agent-card.json")).status_code == 401
            assert (await client.get("/.well-known/agent-card.json", headers={"Authorization": "Bearer invalid"})).status_code == 401
            assert (await client.get("/.well-known/agent-card.json", headers={"Authorization": f"Bearer {token}"})).status_code == 200
        for text in ("A local document", "Локальный учебный документ"):
            events = await delegate_count(text, token, transport=transport)
            assert events and events[-1].task.artifacts[0].parts[0].text == "3"
            task_id = events[-1].task.id
        async def read_task(user_token):
            async with httpx.AsyncClient(transport=transport, headers={"Authorization": f"Bearer {user_token}", "A2A-Version": "1.0"}) as http:
                card = await A2ACardResolver(http, "http://127.0.0.1:41241").get_agent_card()
                a2a = await create_client(card, client_config=ClientConfig(streaming=False, httpx_client=http, supported_protocol_bindings=["JSONRPC"]))
                try:
                    return await a2a.get_task(GetTaskRequest(id=task_id))
                finally:
                    await a2a.close()
        assert (await read_task(token)).id == task_id
        with pytest.raises(Exception, match="(?i)not found"):
            await read_task("b" * 40)
    finally:
        get_settings.cache_clear()


@pytest.mark.anyio
async def test_a2a_postgres_restores_completed_task(monkeypatch):
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to a migrated PostgreSQL database")
    owner = "test_" + uuid4().hex
    token = "t" * 40
    monkeypatch.setenv("AGENT_USERS_JSON", json.dumps({owner: token, "other": "o" * 40}))
    get_settings.cache_clear()
    engine = create_async_engine(url)
    try:
        first = httpx.ASGITransport(app=create_app(task_store=OwnerSafeTaskStore(engine, create_table=False)))
        events = await delegate_count("A local document", token, transport=first)
        task_id = events[-1].task.id
        probe = await asyncio.to_thread(subprocess.run, [sys.executable, "-m", "scripts.check_a2a_task", owner, task_id], capture_output=True, text=True, timeout=30)
        assert probe.returncode == 0 and probe.stdout.strip() == "3", probe.stderr
        store = OwnerSafeTaskStore(engine, create_table=False)
        first_worker = WordCountExecutor(store)
        second_worker = WordCountExecutor(OwnerSafeTaskStore(engine, create_table=False))
        async with first_worker.lease(task_id):
            with pytest.raises(RuntimeError, match="already running"):
                async with second_worker.lease(task_id):
                    pass
        async with second_worker.lease(task_id):
            pass
        with pytest.raises(PermissionError, match="another owner"):
            await store.save(events[-1].task, ServerCallContext(user=Identity("other")))
        stale = Task()
        stale.CopyFrom(events[-1].task)
        stale.status.state = TaskState.TASK_STATE_WORKING
        with pytest.raises(PermissionError, match="already terminal"):
            await store.save(stale, ServerCallContext(user=Identity(owner)))
        pending_id = str(uuid4())
        pending = Task(id=pending_id, context_id=str(uuid4()), status=TaskStatus(state=TaskState.TASK_STATE_WORKING))
        await store.save(pending, ServerCallContext(user=Identity(owner)))
        recover_id = str(uuid4())
        recover = Task(id=recover_id, context_id=str(uuid4()), status=TaskStatus(state=TaskState.TASK_STATE_WORKING),
                       history=[Message(role=Role.ROLE_USER, message_id=str(uuid4()), parts=[Part(text="One two three")])])
        await store.save(recover, ServerCallContext(user=Identity(owner)))
        second = httpx.ASGITransport(app=create_app(task_store=OwnerSafeTaskStore(engine, create_table=False)))
        async with httpx.AsyncClient(transport=second, headers={"Authorization": f"Bearer {token}", "A2A-Version": "1.0"}) as http:
            card = await A2ACardResolver(http, "http://127.0.0.1:41241").get_agent_card()
            client = await create_client(card, client_config=ClientConfig(streaming=False, httpx_client=http, supported_protocol_bindings=["JSONRPC"]))
            try:
                restored = await client.get_task(GetTaskRequest(id=task_id))
                assert restored.artifacts[0].parts[0].text == "3"
                canceled = await client.cancel_task(CancelTaskRequest(id=pending_id))
                assert canceled.status.state == TaskState.TASK_STATE_CANCELED
                request = SendMessageRequest(message=Message(role=Role.ROLE_USER, message_id=str(uuid4()), task_id=recover_id, parts=[Part(text="resume")]))
                recovered = [event async for event in client.send_message(request)]
                assert recovered[-1].task.artifacts[0].parts[0].text == "3"
            finally:
                await client.close()
    finally:
        async with engine.begin() as connection:
            await connection.execute(delete(TaskModel).where(TaskModel.owner == owner))
        await engine.dispose()
        get_settings.cache_clear()


@pytest.mark.anyio
async def test_a2a_cancel_running_task(monkeypatch):
    from app.protocols import a2a_server
    started = asyncio.Event()
    async def slow_tool(*args, **kwargs):
        started.set()
        await asyncio.Event().wait()
    monkeypatch.setattr(a2a_server, "call_local_tool", slow_tool)
    monkeypatch.setenv("AGENT_USERS_JSON", json.dumps({"alice": "a" * 40}))
    get_settings.cache_clear()
    transport = httpx.ASGITransport(app=create_app(task_store=InMemoryTaskStore()))
    try:
        async with httpx.AsyncClient(transport=transport, headers={"Authorization": "Bearer " + "a" * 40, "A2A-Version": "1.0"}) as http:
            card = await A2ACardResolver(http, "http://127.0.0.1:41241").get_agent_card()
            client = await create_client(card, client_config=ClientConfig(streaming=False, httpx_client=http, supported_protocol_bindings=["JSONRPC"]))
            try:
                request = SendMessageRequest(message=Message(role=Role.ROLE_USER, message_id=str(uuid4()), parts=[Part(text="Hello world")]), configuration=SendMessageConfiguration(return_immediately=True))
                events = [event async for event in client.send_message(request)]
                await asyncio.wait_for(started.wait(), 5)
                task_id = events[-1].task.id
                duplicate = SendMessageRequest(message=Message(role=Role.ROLE_USER, message_id=str(uuid4()), task_id=task_id, parts=[Part(text="resume")]))
                with pytest.raises(Exception):
                    await asyncio.wait_for(_collect_events(client, duplicate), 5)
                canceled = await asyncio.wait_for(client.cancel_task(CancelTaskRequest(id=task_id)), 5)
                assert canceled.status.state == TaskState.TASK_STATE_CANCELED
                assert (await client.get_task(GetTaskRequest(id=task_id))).status.state == TaskState.TASK_STATE_CANCELED
            finally:
                await client.close()
    finally:
        get_settings.cache_clear()


async def _collect_events(client, request):
    return [event async for event in client.send_message(request)]
