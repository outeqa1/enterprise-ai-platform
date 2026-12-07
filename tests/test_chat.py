"""Verify the chat API without downloading models or contacting Ollama."""

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage, AIMessageChunk

from app.llm.provider import OllamaProvider
from app.llm.routes import get_provider
from app.llm.schemas import StructuredResponse, ToolResponse
from app.main import app


class FakeProvider:
    async def chat(self, message: str) -> str:
        return f"Reply: {message}"

    async def stream(self, message: str):
        yield "Hello"
        yield " world"

    async def structured(self, message: str) -> StructuredResponse:
        return StructuredResponse(answer=message, uncertainty="None")

    async def chat_with_tool(self, message: str) -> ToolResponse:
        return ToolResponse(answer="2", tool_used=True)


def test_chat_endpoints() -> None:
    app.dependency_overrides[get_provider] = lambda: FakeProvider()
    try:
        with TestClient(app) as client:
            for text in ("Hello", "Здравствуйте"):
                assert client.post("/chat", json={"message": text}).json() == {"answer": f"Reply: {text}"}
            assert client.post("/chat", json={"message": ""}).status_code == 422
            assert client.post("/chat/structured", json={"message": "Hi"}).json() == {"answer": "Hi", "uncertainty": "None"}
            assert client.post("/chat/tools", json={"message": "Count words"}).json() == {"answer": "2", "tool_used": True}
            response = client.post("/chat/stream", json={"message": "Hi"})
            assert response.headers["content-type"].startswith("text/event-stream")
            assert '"token": "Hello world"' in response.text
            assert "event: done" in response.text
    finally:
        app.dependency_overrides.pop(get_provider, None)


def test_provider_failure() -> None:
    class FailedProvider(FakeProvider):
        async def chat(self, message: str) -> str:
            raise ConnectionError("offline")

        async def stream(self, message: str):
            raise ConnectionError("offline")
            yield ""

    app.dependency_overrides[get_provider] = lambda: FailedProvider()
    try:
        with TestClient(app) as client:
            assert client.post("/chat", json={"message": "Hi"}).status_code == 502
            assert "event: error" in client.post("/chat/stream", json={"message": "Hi"}).text
    finally:
        app.dependency_overrides.pop(get_provider, None)


@pytest.mark.anyio
async def test_ollama_tool_loop() -> None:
    class FakeClient:
        def bind_tools(self, tools):
            return self

        async def ainvoke(self, messages, **kwargs):
            if len(messages) == 2:
                return AIMessage(content="", tool_calls=[{"name": "count_words", "args": {"text": "hello world"}, "id": "1"}])
            assert messages[-1].content == "2"
            return AIMessage(content="Two words")

    provider = OllamaProvider("http://127.0.0.1:11434", "test")
    provider.client = FakeClient()
    result = await provider.chat_with_tool("Count hello world")
    assert result == ToolResponse(answer="Two words", tool_used=True)


@pytest.mark.anyio
async def test_unknown_tool_is_rejected() -> None:
    class FakeClient:
        def bind_tools(self, tools):
            return self

        async def ainvoke(self, messages, **kwargs):
            return AIMessage(content="", tool_calls=[{"name": "delete_files", "args": {}, "id": "1"}])

    provider = OllamaProvider("http://127.0.0.1:11434", "test")
    provider.client = FakeClient()
    with pytest.raises(ValueError, match="Unknown tool"):
        await provider.chat_with_tool("Do something")


@pytest.mark.anyio
async def test_empty_final_stream_is_rejected() -> None:
    class FakeClient:
        async def astream(self, messages, **kwargs):
            yield AIMessageChunk(content="")

    provider = OllamaProvider("http://127.0.0.1:11434", "test")
    provider.client = FakeClient()
    with pytest.raises(ValueError, match="no final answer"):
        _ = [chunk async for chunk in provider.stream("Hello")]


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"
