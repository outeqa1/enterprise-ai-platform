"""Run a bounded Orion benchmark against an empty disposable PostgreSQL database."""
import argparse
import asyncio
import json
import re
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import httpx
from qdrant_client import AsyncQdrantClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.agents.graph import router_agent
from app.config import get_settings
from app.demo import load_workspace
from app.demo_models import DemoDocument
from app.models import Document
from app.protocols.mcp_client import call_local_tool
from app.rag import service
from app.rag.metrics import evaluate_retrieval
from app.rag.routes import QuestionRequest, ask


def numeric_match(text: str, answer: str) -> bool:
    return any(re.sub(r'[^0-9]', '', item) == answer for item in re.findall(r'[0-9][0-9\s,.\u00a0\u202f]*', text))


async def main() -> None:
    data = json.loads(Path('data/orion_evaluation.json').read_text(encoding='utf-8'))
    settings = get_settings()
    engine = create_async_engine(settings.database_url)
    owner = 'orion_eval_' + uuid4().hex
    old_collection = service.COLLECTION
    collection = 'orion_eval_' + uuid4().hex
    service.COLLECTION = collection
    client = AsyncQdrantClient(url=settings.qdrant_url)
    report = {'dataset': 'data/orion_evaluation.json', 'k': 3, 'retrieval': {}, 'answers': [], 'routing': [], 'tools': []}
    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            try:
                async with AsyncSession(bind=connection, expire_on_commit=False, join_transaction_mode='create_savepoint') as session:
                    if await session.scalar(select(func.count()).select_from(Document)):
                        raise RuntimeError('Evaluation requires an empty disposable database')
                    await load_workspace(session, owner)
                    memberships = (await session.execute(select(DemoDocument.demo_key, DemoDocument.document_id))).all()
                    ids = {key: str(doc_id) for key, doc_id in memberships}
                    for mode in ('dense', 'bm25', 'hybrid'):
                        groups = {'all': [], 'en': [], 'ru': []}
                        for case in data['cases']:
                            ranked = await service.search(session, case['query'], 3, mode=mode, owner_id=owner)
                            pair = ([item['document_id'] for item in ranked], {ids[key] for key in case['relevant']})
                            groups['all'].append(pair)
                            groups[case['language']].append(pair)
                        report['retrieval'][mode] = {lang: evaluate_retrieval(items, 3) for lang, items in groups.items()}
                    async with httpx.AsyncClient(timeout=180) as http:
                        for case in data['cases']:
                            start = perf_counter()
                            baseline = await http.post(settings.ollama_base_url.rstrip('/') + '/api/chat', json={'model': settings.ollama_model, 'stream': False, 'think': False, 'messages': [{'role': 'user', 'content': case['query']}], 'options': {'temperature': 0, 'num_predict': 256}})
                            baseline.raise_for_status()
                            baseline_text = baseline.json()['message']['content']
                            baseline_seconds = perf_counter() - start
                            start = perf_counter()
                            try:
                                grounded = await ask(QuestionRequest(query=case['query'], limit=3), session, owner)
                                rag_error = None
                            except Exception as exc:
                                grounded = {'answer': '', 'sources': []}
                                rag_error = type(exc).__name__
                            rag_seconds = perf_counter() - start
                            relevant_ids = {ids[key] for key in case['relevant']}
                            sources = grounded['sources']
                            report['answers'].append({'id': case['id'], 'language': case['language'], 'baseline_numeric_match': numeric_match(baseline_text, case['answer_numeric']), 'rag_numeric_match': numeric_match(grounded['answer'], case['answer_numeric']), 'citation_relevant': bool(sources) and all(source['document_id'] in relevant_ids and source['quotes'] for source in sources), 'baseline_seconds': round(baseline_seconds, 3), 'rag_seconds': round(rag_seconds, 3), 'rag_error': rag_error, 'baseline_answer': baseline_text, 'rag_answer': grounded['answer'], 'sources': sources})
                    for prompt, route in [('Count words: "one two three"', 'tool'), ('Посчитай слова: «один два три»', 'tool'), ('Find in documents vacation policy', 'rag'), ('Найди в документах политику отпусков', 'rag')]:
                        result = await router_agent({'request': prompt})
                        report['routing'].append({'prompt': prompt, 'expected': route, 'actual': result['route']})
                    for value in ('one two three', 'один два три'):
                        try:
                            result = await call_local_tool('count_words', {'text': value})
                            report['tools'].append({'language': 'ru' if value.startswith('один') else 'en', 'expected': 3, 'actual': str(result)})
                        except Exception as exc:
                            report['tools'].append({'expected': 3, 'error': type(exc).__name__})
            finally:
                await transaction.rollback()
    finally:
        if await client.collection_exists(collection):
            await client.delete_collection(collection)
        await client.close()
        await engine.dispose()
        service.COLLECTION = old_collection
    output = json.dumps(report, ensure_ascii=False, indent=2)
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.output:
        args.output.write_text(output + '\n', encoding='utf-8')
    else:
        print(output)


if __name__ == '__main__':
    asyncio.run(main())
