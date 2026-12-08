"""API integration tests with PostgreSQL and transaction rollback."""

import os
from collections.abc import AsyncIterator
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.database import get_session
from app.agents.auth import authenticate
from app.main import app


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set TEST_DATABASE_URL to a migrated PostgreSQL database")
    engine = create_async_engine(url)
    async with engine.connect() as connection:
        transaction = await connection.begin()

        async def session_override() -> AsyncIterator[AsyncSession]:
            async with AsyncSession(bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint") as session:
                yield session

        app.dependency_overrides[get_session] = session_override
        app.dependency_overrides[authenticate] = lambda: "test_owner"
        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as test_client:
                yield test_client
        finally:
            app.dependency_overrides.pop(get_session, None)
            app.dependency_overrides.pop(authenticate, None)
            await transaction.rollback()
    await engine.dispose()


@pytest.mark.anyio
async def test_document_crud(client: AsyncClient) -> None:
    payload = {"title": "Example", "content": "Document text", "source": "manual"}
    created = await client.post("/documents", json=payload)
    assert created.status_code == 201
    document = created.json()
    assert document["title"] == payload["title"]
    assert document["content"] == payload["content"]
    assert document["created_at"] and document["updated_at"]
    document_id = document["id"]

    fetched = await client.get(f"/documents/{document_id}")
    assert fetched.status_code == 200
    assert fetched.json() == document
    listed = await client.get("/documents", params={"limit": 100})
    assert listed.status_code == 200
    assert any(item["id"] == document_id for item in listed.json())

    updated = await client.put(f"/documents/{document_id}", json={"title": "Updated", "content": "New text"})
    assert updated.status_code == 200
    assert updated.json()["title"] == "Updated"
    assert updated.json()["source"] is None
    deleted = await client.delete(f"/documents/{document_id}")
    assert deleted.status_code == 204
    assert deleted.content == b""
    assert (await client.get(f"/documents/{document_id}")).status_code == 404


@pytest.mark.anyio
async def test_missing_and_invalid_documents(client: AsyncClient) -> None:
    missing = str(uuid4())
    assert (await client.get(f"/documents/{missing}")).status_code == 404
    assert (await client.put(f"/documents/{missing}", json={"title": "a", "content": "b"})).status_code == 404
    assert (await client.delete(f"/documents/{missing}")).status_code == 404
    assert (await client.post("/documents", json={"title": "", "content": "text"})).status_code == 422
    assert (await client.post("/documents", json={"title": "a", "content": "x" * 200001})).status_code == 422
    assert (await client.get("/documents", params={"limit": 101})).status_code == 422
    assert (await client.get("/documents/not-a-uuid")).status_code == 422


@pytest.mark.anyio
async def test_bulk_delete_checks_entire_selection_before_deleting(client: AsyncClient) -> None:
    doc = (await client.post("/documents", json={"title": "Personal", "content": "Example"})).json()
    app.dependency_overrides[authenticate] = lambda: "second_owner"
    other = (await client.post("/documents", json={"title": "Other", "content": "Example"})).json()
    app.dependency_overrides[authenticate] = lambda: "test_owner"
    result = await client.post("/documents/bulk-delete", json={"ids": [doc["id"], other["id"]]})
    assert result.status_code == 404
    assert (await client.get(f"/documents/{doc['id']}")).status_code == 200
    assert (await client.post("/documents/bulk-delete", json={"ids": []})).status_code == 422
    assert (await client.post("/documents/bulk-delete", json={"ids": [doc["id"], doc["id"]]})).status_code == 204
    app.dependency_overrides[authenticate] = lambda: "second_owner"
    assert (await client.get(f"/documents/{other['id']}")).status_code == 200
