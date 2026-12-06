"""Protocol integration tests that do not require a model download."""

import pytest
import json
import httpx
from a2a.client import A2ACardResolver, ClientConfig, create_client
from a2a.types import GetTaskRequest

from app.config import get_settings
from app.protocols.a2a_client import delegate_count
from app.protocols.a2a_server import create_app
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
        app = create_app()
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
