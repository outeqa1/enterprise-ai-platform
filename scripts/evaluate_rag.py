"""Evaluate retrieval using isolated test data and a temporary Qdrant collection."""

import asyncio
import json
from pathlib import Path
from uuid import uuid4

from qdrant_client import AsyncQdrantClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.config import get_settings
from app.models import Document
from app.rag import service
from app.rag.metrics import evaluate_retrieval
from app.rag.models import DocumentChunk


async def main() -> None:
    data = json.loads(Path("data/rag_evaluation.json").read_text(encoding="utf-8"))
    settings = get_settings()
    engine = create_async_engine(settings.database_url)
    collection = f"rag_eval_{uuid4().hex}"
    owner = f"eval_{uuid4().hex}"
    old_collection = service.COLLECTION
    service.COLLECTION = collection
    qdrant = AsyncQdrantClient(url=settings.qdrant_url)
    try:
        async with engine.connect() as connection:
            transaction = await connection.begin()
            try:
                async with AsyncSession(bind=connection, expire_on_commit=False, join_transaction_mode="create_savepoint") as session:
                    if await session.scalar(select(func.count()).select_from(DocumentChunk)):
                        raise RuntimeError("Use an isolated empty test database for evaluation")
                    ids = {}
                    for item in data["documents"]:
                        document = Document(title=item["id"], content=item["text"], source="synthetic evaluation", owner_id=owner)
                        session.add(document)
                        await session.flush()
                        ids[item["id"]] = str(document.id)
                        await service.index_document(session, document.id, 64, 8, owner)
                    reports = {}
                    for mode in ("dense", "bm25", "hybrid"):
                        cases = {"all": [], "en": [], "ru": []}
                        for query in data["queries"]:
                            results = await service.search(session, query["query"], 3, mode=mode, owner_id=owner)
                            ranked = [item["document_id"] for item in results]
                            relevant = {ids[item] for item in query["relevant"]}
                            cases["all"].append((ranked, relevant))
                            cases[query["language"]].append((ranked, relevant))
                        reports[mode] = {language: evaluate_retrieval(items, 3) for language, items in cases.items()}
                    print(json.dumps(reports, ensure_ascii=False, indent=2))
            finally:
                await transaction.rollback()
    finally:
        if await qdrant.collection_exists(collection):
            await qdrant.delete_collection(collection)
        await qdrant.close()
        await engine.dispose()
        service.COLLECTION = old_collection


if __name__ == "__main__":
    asyncio.run(main())
