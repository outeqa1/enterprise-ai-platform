"""Exercise conversation persistence, model context, and owner isolation."""
import os
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.agents.auth import authenticate
from app.database import get_session
from app.llm import conversations
from app.main import app


@pytest.fixture
def anyio_backend():
    return 'asyncio'


@pytest.mark.anyio
async def test_conversation_persistence_context_and_isolation(monkeypatch):
    url = os.environ.get('TEST_DATABASE_URL')
    if not url:
        pytest.skip('TEST_DATABASE_URL is required')
    engine = create_async_engine(url)
    factory = async_sessionmaker(engine, expire_on_commit=False)
    owner = f'test_{uuid4().hex}'
    selected = [owner]
    observed = []

    class FakeProvider:
        async def stream_history(self, history, thinking=False):
            observed.append(history)
            for chunk in ('<thi', 'nk>hidden', '</thi', 'nk>answer'):
                yield chunk

    async def override():
        async with factory() as session:
            yield session

    monkeypatch.setattr(conversations, 'get_engine', lambda: engine)
    monkeypatch.setattr(conversations, 'get_provider', lambda: FakeProvider())
    app.dependency_overrides[get_session] = override
    app.dependency_overrides[authenticate] = lambda: selected[0]
    chat_id = None
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as client:
            created = await client.post('/conversations', json={'title': 'New chat'})
            assert created.status_code == 201
            chat_id = created.json()['id']
            for index, message in enumerate(('Hello', 'What did I say?')):
                result = await client.post(f'/conversations/{chat_id}/stream', json={'message': message})
                assert 'event: done' in result.text
                assert 'hidden' not in result.text and 'think' not in result.text
                if index == 0:
                    assert (await client.get('/conversations')).json()[0]['title'] == 'Hello'
                    # Existing records can predate reasoning filtering.
                    from sqlalchemy import update
                    from app.llm.models import ConversationMessage
                    async with factory() as session:
                        await session.execute(update(ConversationMessage).where(ConversationMessage.conversation_id == chat_id, ConversationMessage.role == 'assistant').values(content='legacy reasoning</think>answer'))
                        await session.commit()
                    displayed = (await client.get(f'/conversations/{chat_id}/messages')).json()
                    assert displayed[-1]['text'] == 'answer'
            assert observed[-1] == [('user', 'Hello'), ('assistant', 'answer'), ('user', 'What did I say?')]
            assert len((await client.get(f'/conversations/{chat_id}/messages')).json()) == 4
            assert (await client.patch(f'/conversations/{chat_id}', json={'title': 'Renamed'})).json()['title'] == 'Renamed'
            selected[0] = 'other_owner'
            assert (await client.get('/conversations')).json() == []
            assert (await client.get(f'/conversations/{chat_id}/messages')).status_code == 404
            assert (await client.delete(f'/conversations/{chat_id}')).status_code == 404
            assert (await client.patch(f'/conversations/{chat_id}', json={'title': 'Other'})).status_code == 404
            selected[0] = owner
            assert (await client.delete(f'/conversations/{chat_id}')).status_code == 204
            chat_id = None
    finally:
        if chat_id:
            async with factory() as session:
                from sqlalchemy import delete
                from app.llm.models import Conversation
                await session.execute(delete(Conversation).where(Conversation.id == chat_id, Conversation.owner_id == owner))
                await session.commit()
        app.dependency_overrides.pop(get_session, None)
        app.dependency_overrides.pop(authenticate, None)
        await engine.dispose()
