"""Demo corpus and owner isolation regression checks."""
import os
from pathlib import Path
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.agents.auth import authenticate
from app.database import get_session
from app.demo import load_corpus
from app.main import app
from app.rag.ingestion import extract_pages


def test_demo_corpus_is_bilingual_and_extractable() -> None:
    corpus = load_corpus()
    assert len(corpus) == 20
    assert len({entry['key'] for entry, _ in corpus}) == 20
    assert {entry['language'] for entry, _ in corpus} == {'en', 'ru'}
    assert {Path(entry['filename']).suffix for entry, _ in corpus} == {'.pdf', '.docx', '.txt', '.md'}
    for entry, data in corpus:
        pages = extract_pages(entry['filename'], data)
        assert pages and 'Orion Technologies' in pages[0].text
        assert len(pages[0].text) > 100
        if entry['language'] == 'ru':
            assert any('а' <= ch.lower() <= 'я' for ch in pages[0].text)
            assert '???' not in pages[0].text


@pytest.mark.anyio
async def test_demo_does_not_claim_or_delete_personal_documents(monkeypatch: pytest.MonkeyPatch) -> None:
    url = os.environ.get('TEST_DATABASE_URL')
    if not url:
        pytest.skip('Set TEST_DATABASE_URL to a migrated disposable database')
    from app import demo
    async def fake_index(*args, **kwargs):
        return 1
    async def fake_reconcile(*args, **kwargs):
        return {}
    monkeypatch.setattr(demo, 'index_document', fake_index)
    monkeypatch.setattr(demo, 'reconcile_qdrant', fake_reconcile)
    owner = 'demo_test_' + uuid4().hex
    other = 'demo_test_' + uuid4().hex
    engine = create_async_engine(url)
    async with engine.connect() as connection:
        transaction = await connection.begin()
        async def override():
            async with AsyncSession(bind=connection, expire_on_commit=False, join_transaction_mode='create_savepoint') as session:
                yield session
        app.dependency_overrides[get_session] = override
        app.dependency_overrides[authenticate] = lambda: owner
        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as client:
                item, data = load_corpus()[0]
                uploaded = await client.post('/rag/documents', files={'file': (item['filename'], data)})
                assert uploaded.status_code == 201
                personal = uploaded.json()['document_id']
                first = await client.post('/demo/workspace')
                assert first.status_code == 200, first.text
                assert first.json()['imported'] == 19
                assert first.json()['skipped_personal_duplicates'] == 1
                assert (await client.get('/documents/library')).json()['demo_count'] == 19
                second = await client.post('/demo/workspace')
                assert second.json()['imported'] == 0
                app.dependency_overrides[authenticate] = lambda: other
                assert (await client.get('/documents/library')).json()['demo_count'] == 0
                assert (await client.delete('/demo/workspace')).json()['removed'] == 0
                assert (await client.get(f'/documents/{personal}')).status_code == 404
                app.dependency_overrides[authenticate] = lambda: owner
                assert (await client.delete('/demo/workspace')).json()['removed'] == 19
                assert (await client.get('/documents/library')).json()['demo_count'] == 0
                assert (await client.get(f'/documents/{personal}')).status_code == 200
        finally:
            app.dependency_overrides.pop(get_session, None)
            app.dependency_overrides.pop(authenticate, None)
            await transaction.rollback()
    await engine.dispose()


@pytest.fixture
def anyio_backend():
    return 'asyncio'

@pytest.mark.anyio
async def test_real_demo_indexing_in_isolated_collection(monkeypatch: pytest.MonkeyPatch) -> None:
    if os.environ.get('TEST_DEMO_REAL') != '1':
        pytest.skip('Set TEST_DEMO_REAL=1 for local model and Qdrant integration')
    from app import demo
    from app.rag import service
    from qdrant_client import AsyncQdrantClient
    original = demo.load_corpus
    monkeypatch.setattr(demo, 'load_corpus', lambda: [entry for entry in original() if entry[0]['key'] in {'vacation_en', 'vacation_ru'}])
    collection = 'test_demo_' + uuid4().hex
    monkeypatch.setattr(service, 'COLLECTION', collection)
    engine = create_async_engine(os.environ['TEST_DATABASE_URL'])
    owner = 'demo_real_' + uuid4().hex
    async with engine.connect() as connection:
        transaction = await connection.begin()
        async def override():
            async with AsyncSession(bind=connection, expire_on_commit=False, join_transaction_mode='create_savepoint') as session:
                yield session
        app.dependency_overrides[get_session] = override
        app.dependency_overrides[authenticate] = lambda: owner
        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as client:
                response = await client.post('/demo/workspace')
                assert response.status_code == 200, response.text
                assert response.json()['indexed'] == 2
                for query in ('How many paid vacation days?', 'Сколько дней оплачиваемого отпуска?'):
                    result = await client.post('/rag/search', json={'query': query})
                    assert result.status_code == 200
                    assert result.json()['results']
                assert (await client.delete('/demo/workspace')).json()['removed'] == 2
        finally:
            app.dependency_overrides.pop(get_session, None)
            app.dependency_overrides.pop(authenticate, None)
            await transaction.rollback()
            qdrant = AsyncQdrantClient(url=service.get_settings().qdrant_url)
            try:
                if await qdrant.collection_exists(collection):
                    await qdrant.delete_collection(collection)
            finally:
                await qdrant.close()
    await engine.dispose()


def test_orion_ground_truth_is_bilingual_and_unambiguous() -> None:
    import json
    from scripts.evaluate_orion import numeric_match
    dataset = json.loads(Path('data/orion_evaluation.json').read_text(encoding='utf-8'))
    cases = dataset['cases']
    assert sum(case['language'] == 'ru' for case in cases) == 3
    assert all(any('а' <= ch.lower() <= 'я' for ch in case['query']) for case in cases if case['language'] == 'ru')
    assert numeric_match('The surplus was $600,000.', '600000')
    assert not numeric_match('2026 revenue was $600, and expenses were $000.', '600000')
