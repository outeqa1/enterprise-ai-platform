"""Agent authentication, persistence and human-approval integration tests."""

import asyncio
import json
import os
import sys
import subprocess
import ormsgpack
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.agents import graph as agent_graph
from app.agents.checkpoint import persistent_graph
from app.agents.checkpoint import RestrictedSerializer, restricted_hook
from app.agents.graph import PlanDecision, ReviewDecision, RoutingDecision
from app.agents.models import AgentMemory, AgentRun
from app.config import get_settings
from app.database import get_engine
from app.main import app

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

TOKEN_A = "a" * 40
TOKEN_B = "b" * 40
HEAD_A = {"Authorization": f"Bearer {TOKEN_A}"}
HEAD_B = {"Authorization": f"Bearer {TOKEN_B}"}


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def agent_env(monkeypatch, anyio_backend):
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is required for agent integration tests")
    suffix = uuid4().hex
    owner_a, owner_b = f"a_{suffix}", f"b_{suffix}"
    monkeypatch.setenv("AGENT_USERS_JSON", json.dumps({owner_a: TOKEN_A, owner_b: TOKEN_B}))
    monkeypatch.setenv("DATABASE_URL", url)
    get_settings.cache_clear()
    yield owner_a, owner_b
    if get_engine.cache_info().currsize:
        await get_engine().dispose()
        get_engine.cache_clear()
    get_settings.cache_clear()


async def fake_decision(schema, instruction, data):
    if schema is RoutingDecision:
        return RoutingDecision(route="classification")
    if schema is PlanDecision:
        return PlanDecision(plan="Classify the supplied text")
    return ReviewDecision(acceptable=True, reason="ok")


@pytest.mark.anyio
@pytest.mark.parametrize(("message", "route"), [
    ('Count the words in "one two three"', 'tool'),
    ('Сколько слов в тексте «один два три»?', 'tool'),
    ('What does the uploaded document say about leave?', 'rag'),
    ('Что сказано о бюджете в загруженном файле?', 'rag'),
    ('Classify this invoice', 'classification'),
    ('Классифицируй документ', 'classification'),
])
async def test_explicit_routing_does_not_trust_wrong_model(monkeypatch, message, route):
    monkeypatch.setattr(agent_graph, 'structured_decision', fake_decision)
    assert (await agent_graph.router_agent({'request': message, 'steps': 0}))['route'] == route


@pytest.mark.anyio
@pytest.mark.parametrize('message', ['Count words: one two three', 'Посчитай слова в «один два три»'])
async def test_tool_argument_and_deterministic_review(monkeypatch, message):
    from types import SimpleNamespace
    seen = []
    async def call(name, arguments):
        seen.append(arguments['text'])
        return SimpleNamespace(content=[SimpleNamespace(text='3')])
    monkeypatch.setattr(agent_graph, 'call_local_tool', call)
    monkeypatch.setattr(agent_graph, 'structured_decision', fake_decision)
    result = await agent_graph.tool_agent({'request': message, 'steps': 0})
    assert len(seen[0].split()) == 3
    assert (await agent_graph.reviewer_agent({'request': message, 'route': 'tool', 'result': result['result'], 'steps': 1}))['status'] == 'completed'
    assert (await agent_graph.reviewer_agent({'request': message, 'route': 'tool', 'result': '16', 'steps': 1}))['status'] == 'failed'


@pytest.mark.anyio
async def test_review_handles_unreliable_model_and_missing_sources(monkeypatch):
    async def wrong_review(*args, **kwargs):
        return ReviewDecision(acceptable=False, reason='incorrect model judgment')
    monkeypatch.setattr(agent_graph, 'structured_decision', wrong_review)
    cited = {'request': 'What is in the document?', 'route': 'rag', 'result': 'Budget is 5400 [1]', 'sources': [{'quotes': ['Budget is 5400']}], 'steps': 1}
    assert (await agent_graph.reviewer_agent(cited))['status'] == 'completed'
    assert (await agent_graph.reviewer_agent({**cited, 'sources': []}))['status'] == 'failed'


@pytest.mark.anyio
async def test_background_run_reports_completed_stages(agent_env, monkeypatch):
    monkeypatch.setattr(agent_graph, 'structured_decision', fake_decision)
    thread_id = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as client:
            response = await client.post('/agents/runs?background=true', headers=HEAD_A, json={'message': 'Classify a report'})
            assert response.status_code == 200
            thread_id = response.json()['thread_id']
            for _ in range(100):
                view = (await client.get(f'/agents/runs/{thread_id}', headers=HEAD_A)).json()
                if view['status'] == 'awaiting_approval':
                    break
                await asyncio.sleep(0.05)
            assert view['status'] == 'awaiting_approval'
            assert view['events'] == ['router', 'planner']
            assert (await client.get(f'/agents/runs/{thread_id}', headers=HEAD_B)).status_code == 404
    finally:
        if thread_id:
            async with persistent_graph() as graph:
                await graph.checkpointer.adelete_thread(thread_id)
            async with async_sessionmaker(get_engine(), expire_on_commit=False)() as session:
                await session.execute(delete(AgentRun).where(AgentRun.id == UUID(thread_id)))
                await session.commit()


def test_checkpoint_rejects_untrusted_constructor():
    encoded = ormsgpack.packb(["os", "system", {"command": "ignored"}])
    with pytest.raises(ValueError, match="disallowed"):
        restricted_hook(2, encoded)
    with pytest.raises(ValueError, match="constructors"):
        RestrictedSerializer().loads_typed(("json", b'{"nested":{"lc":2,"type":"constructor"}}'))
    encoded = ormsgpack.packb(["langgraph.types", "Interrupt", {"value": "x", "id": "safe", "response_schema": {"type": "object"}}])
    with pytest.raises(ValueError, match="disallowed"):
        restricted_hook(2, encoded)


@pytest.mark.anyio
async def test_routing_planning_and_review_fallback(monkeypatch):
    async def unavailable(*args, **kwargs):
        raise TimeoutError("offline")

    monkeypatch.setattr(agent_graph, "structured_decision", unavailable)
    route = await agent_graph.router_agent({"request": "Посчитай слова", "steps": 0})
    assert route["route"] == "tool"
    plan = await agent_graph.planner_agent({"route": "tool", "steps": 1})
    assert "word-count" in plan["plan"]
    review = await agent_graph.reviewer_agent({"result": "3", "steps": 4})
    assert review["status"] == "completed"


@pytest.mark.anyio
async def test_auth_checkpoint_restart_memory_and_isolation(agent_env, monkeypatch, tmp_path):
    from types import SimpleNamespace
    owner_a, owner_b = agent_env
    observed = []

    async def capture_decision(schema, instruction, data):
        observed.append(data)
        return await fake_decision(schema, instruction, data)

    monkeypatch.setattr(agent_graph, "structured_decision", capture_decision)
    model = tmp_path / "model.joblib"
    model.write_text("placeholder")
    monkeypatch.setattr(agent_graph, "get_settings", lambda: SimpleNamespace(model_path=model))
    monkeypatch.setattr(agent_graph, "classify_text", lambda text, path: "finance")
    thread_id = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            assert (await client.post("/agents/runs", json={"message": "Hello"})).status_code == 401
            assert (await client.post("/agents/memories", headers=HEAD_A, json={"namespace": "work", "content": "Use concise replies"})).status_code == 201
            assert (await client.get("/agents/memories/work", headers=HEAD_B)).json()["items"] == []
            response = await client.post("/agents/runs", headers=HEAD_A, json={"message": "Classify an invoice", "memory_namespace": "work"})
            assert response.status_code == 200, response.text
            data = response.json()
            assert data["status"] == "awaiting_approval"
            assert data['events'] == ['router', 'planner']
            assert any("Use concise replies" in item.get("memory", []) for item in observed)
            thread_id = data["thread_id"]
            assert (await client.get(f"/agents/runs/{thread_id}", headers=HEAD_B)).status_code == 404
            assert (await client.get(f"/agents/runs/{thread_id}", headers=HEAD_A)).json()["status"] == "awaiting_approval"
        # A new graph/checkpointer and client simulate process-local state loss.
        probe = await asyncio.to_thread(subprocess.run, [sys.executable, "-m", "scripts.check_agent_checkpoint", thread_id],
                                        capture_output=True, text=True, timeout=30)
        assert probe.returncode == 0, probe.stderr
        assert probe.stdout.strip() == "pending"
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            assert (await client.post(f"/agents/runs/{thread_id}/resume", headers=HEAD_B, json={"approved": True})).status_code == 404
            result = await client.post(f"/agents/runs/{thread_id}/resume", headers=HEAD_A, json={"approved": True})
            assert result.status_code == 200, result.text
            assert result.json()["status"] == "completed"
            assert result.json()['events'] == ['router', 'planner', 'approval', 'classification', 'reviewer']
            assert result.json()["result"] == "finance"
            restored = await client.get(f"/agents/runs/{thread_id}", headers=HEAD_A)
            assert restored.json()["status"] == "completed"
            assert restored.json()["result"] == "finance"
            assert (await client.post(f"/agents/runs/{thread_id}/resume", headers=HEAD_A, json={"approved": True})).status_code == 404
    finally:
        if thread_id:
            async with persistent_graph() as graph:
                await graph.checkpointer.adelete_thread(thread_id)
        engine = create_async_engine(os.environ["TEST_DATABASE_URL"])
        async with async_sessionmaker(engine)() as session:
            await session.execute(delete(AgentMemory).where(AgentMemory.owner_id.in_([owner_a, owner_b])))
            if thread_id:
                await session.execute(delete(AgentRun).where(AgentRun.id == UUID(thread_id)))
            await session.commit()
        await engine.dispose()


@pytest.mark.anyio
async def test_resume_lock_excludes_concurrent_requests(agent_env, monkeypatch):
    owner_a, _ = agent_env
    monkeypatch.setattr(agent_graph, "structured_decision", fake_decision)
    entered, release = asyncio.Event(), asyncio.Event()

    async def blocked_agent(state):
        entered.set()
        await release.wait()
        return {"result": "finance", "sources": [], "steps": state["steps"] + 1}

    monkeypatch.setattr(agent_graph, "classification_agent", blocked_agent)
    thread_id = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            start = await client.post("/agents/runs", headers=HEAD_A, json={"message": "test", "route": "classification"})
            assert start.status_code == 200, start.text
            thread_id = start.json()["thread_id"]
            first = asyncio.create_task(client.post(f"/agents/runs/{thread_id}/resume", headers=HEAD_A, json={"approved": True}))
            await asyncio.wait_for(entered.wait(), 20)
            second = await client.post(f"/agents/runs/{thread_id}/resume", headers=HEAD_A, json={"approved": True})
            assert second.status_code == 409, second.text
            release.set()
            assert (await first).json()["status"] == "completed"
    finally:
        release.set()
        if thread_id:
            async with persistent_graph() as graph:
                await graph.checkpointer.adelete_thread(thread_id)
            engine = create_async_engine(os.environ["TEST_DATABASE_URL"])
            async with async_sessionmaker(engine)() as session:
                await session.execute(delete(AgentRun).where(AgentRun.id == UUID(thread_id)))
                await session.commit()
            await engine.dispose()
