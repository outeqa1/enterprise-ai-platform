"""Asynchronous indexing and bounded hybrid retrieval over local stores."""

import hashlib
import re
from uuid import UUID, uuid4

import numpy as np
from fastapi.concurrency import run_in_threadpool
from qdrant_client import AsyncQdrantClient, models as qm
from rank_bm25 import BM25L
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import Document
from app.nlp.embeddings import get_embedder
from app.rag.ingestion import Page, split_pages
from app.rag.models import DocumentChunk, SourcePage

COLLECTION = "document_chunks_v1"
MAX_CHUNKS = 10000


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def tokenize(text: str) -> list[str]:
    return re.findall(r"\w+", text.casefold(), flags=re.UNICODE)


def reciprocal_rank_fusion(rankings: list[list[str]], k: int = 60) -> dict[str, float]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        seen: set[str] = set()
        for rank, item in enumerate(ranking, 1):
            if item not in seen:
                scores[item] = scores.get(item, 0.0) + 1 / (k + rank)
                seen.add(item)
    return scores


def rerank_hybrid(query: str, valid: dict, dense: list[str], limit: int) -> list[dict]:
    ids = list(valid)
    corpus = [tokenize(valid[item][0].text) or ["__empty__"] for item in ids]
    scores = BM25L(corpus).get_scores(tokenize(query))
    sparse = [ids[i] for i in np.argsort(-scores) if scores[i] > 0]
    candidates = reciprocal_rank_fusion([dense[:100], sparse[:100]])
    qtokens = set(tokenize(query))
    # Lightweight reranking uses query-token overlap; it does not require another model download.
    ranked = sorted(candidates, key=lambda item: (len(qtokens & set(tokenize(valid[item][0].text))) / max(len(qtokens), 1), candidates[item]), reverse=True)
    return [{"chunk_id": item, "document_id": str(valid[item][1].id), "title": valid[item][1].title,
             "page": valid[item][0].page_number, "text": valid[item][0].text,
             "rrf_score": candidates[item]} for item in ranked[:limit]]


async def index_document(session: AsyncSession, document_id: UUID, chunk_size: int, overlap: int) -> int:
    document = await session.scalar(select(Document).where(Document.id == document_id).with_for_update())
    if document is None:
        raise LookupError("Document not found")
    pages = list((await session.scalars(select(SourcePage).where(SourcePage.document_id == document_id).order_by(SourcePage.ordinal))).all())
    original = "\n\n".join(page.text for page in pages)
    source = [Page(page.text, page.page_number) for page in pages] if original == document.content else [Page(document.content, None)]
    chunks = await run_in_threadpool(split_pages, source, chunk_size, overlap)
    if not chunks or len(chunks) > 500:
        raise ValueError("Document must produce between 1 and 500 chunks")
    def validate_token_lengths() -> None:
        tokenizer = get_embedder().tokenizer
        for chunk in chunks:
            if len(tokenizer(chunk.text, truncation=False)["input_ids"]) > 128:
                raise ValueError("A chunk exceeds the embedding model's 128-token limit; use a smaller chunk_size")

    await run_in_threadpool(validate_token_lengths)
    vectors = await run_in_threadpool(lambda: get_embedder().encode([chunk.text for chunk in chunks]).tolist())
    digest = content_hash(document.content)
    ids = [uuid4() for _ in chunks]
    old_ids = list((await session.scalars(select(DocumentChunk.id).where(DocumentChunk.document_id == document_id))).all())
    client = AsyncQdrantClient(url=get_settings().qdrant_url)
    try:
        if not await client.collection_exists(COLLECTION):
            await client.create_collection(COLLECTION, vectors_config=qm.VectorParams(size=384, distance=qm.Distance.COSINE))
        await client.upsert(COLLECTION, points=[qm.PointStruct(id=str(point_id), vector=vector,
                            payload={"document_id": str(document_id)}) for point_id, vector in zip(ids, vectors)], wait=True)
        await session.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
        session.add_all([DocumentChunk(id=point_id, document_id=document_id, page_number=chunk.number,
                         text=chunk.text, content_hash=digest, embedding=vector)
                         for point_id, chunk, vector in zip(ids, chunks, vectors)])
        await session.commit()
        if old_ids:
            await client.delete(COLLECTION, points_selector=qm.PointIdsList(points=[str(item) for item in old_ids]), wait=True)
    finally:
        await client.close()
    return len(chunks)


async def search(session: AsyncSession, query: str, limit: int, backend: str = "pgvector") -> list[dict]:
    vector = (await run_in_threadpool(lambda: get_embedder().encode([query]).tolist()))[0]
    rows = (await session.execute(select(DocumentChunk, Document).join(Document).limit(MAX_CHUNKS + 1))).all()
    if len(rows) > MAX_CHUNKS:
        raise ValueError("The local BM25 corpus limit is 10000 chunks")
    valid = {str(chunk.id): (chunk, document) for chunk, document in rows
             if chunk.content_hash == content_hash(document.content)}
    if not valid:
        return []
    if backend == "qdrant":
        client = AsyncQdrantClient(url=get_settings().qdrant_url)
        try:
            result = await client.query_points(COLLECTION, query=vector, limit=min(1000, len(rows)), with_payload=False)
        finally:
            await client.close()
        dense = [str(point.id) for point in result.points if str(point.id) in valid]
    elif backend == "pgvector":
        ordered = (await session.scalars(select(DocumentChunk.id).order_by(DocumentChunk.embedding.cosine_distance(vector)).limit(MAX_CHUNKS))).all()
        dense = [str(item) for item in ordered if str(item) in valid]
    else:
        raise ValueError("Unknown dense backend")

    return await run_in_threadpool(rerank_hybrid, query, valid, dense, limit)
