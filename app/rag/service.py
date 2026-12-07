"""Asynchronous indexing and bounded hybrid retrieval over local stores."""

import hashlib
import os
import re
from uuid import UUID, uuid4

import numpy as np
from fastapi.concurrency import run_in_threadpool
from qdrant_client import AsyncQdrantClient, models as qm
from rank_bm25 import BM25L
from sqlalchemy import delete, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import Document
from app.nlp.embeddings import get_embedder
from app.rag.ingestion import Page, split_pages
from app.rag.models import DocumentChunk, SourcePage
from app.rag.rerank import get_reranker
from app.observability import instrument_operation

COLLECTION = os.environ.get("QDRANT_COLLECTION", "document_chunks_v1")
MAX_CHUNKS = 10000
SYNC_LOCK_ID = 73142917


class ReconciliationError(Exception):
    """PostgreSQL is authoritative, but Qdrant could not be reconciled."""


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


def rerank_hybrid(query: str, valid: dict, dense: list[str], limit: int, mode: str = "hybrid", rerank: bool = False) -> list[dict]:
    ids = list(valid)
    corpus = [tokenize(valid[item][0].text) or ["__empty__"] for item in ids]
    scores = BM25L(corpus).get_scores(tokenize(query))
    sparse = [ids[i] for i in np.argsort(-scores) if scores[i] > 0]
    candidates = reciprocal_rank_fusion([dense[:100], sparse[:100]]) if mode == "hybrid" else {}
    ranked = (sorted(candidates, key=lambda item: candidates[item], reverse=True) if mode == "hybrid"
              else dense[:100] if mode == "dense" else sparse[:100])
    if rerank and ranked:
        model_path = get_settings().reranker_model_path
        if not model_path:
            raise ValueError("Set RERANKER_MODEL_PATH to an approved local cross-encoder")
        reranker_scores = get_reranker(model_path).scores(query, [valid[item][0].text for item in ranked])
        ranked = [item for _, item in sorted(zip(reranker_scores, ranked), reverse=True)]
    unique = []
    seen_text = set()
    for item in ranked:
        normalized = ' '.join(valid[item][0].text.split()).casefold()
        if normalized not in seen_text:
            seen_text.add(normalized)
            unique.append(item)
        if len(unique) == limit:
            break
    return [{"chunk_id": item, "document_id": str(valid[item][1].id), "title": valid[item][1].title,
             "page": valid[item][0].page_number, "text": valid[item][0].text,
             "rrf_score": candidates.get(item)} for item in unique]


@instrument_operation('rag_index')
async def index_document(session: AsyncSession, document_id: UUID, chunk_size: int, overlap: int, owner_id: str) -> int:
    await session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": SYNC_LOCK_ID})
    document = await session.scalar(select(Document).where(Document.id == document_id, Document.owner_id == owner_id).with_for_update())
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
    await session.execute(delete(DocumentChunk).where(DocumentChunk.document_id == document_id))
    session.add_all([DocumentChunk(id=point_id, document_id=document_id, page_number=chunk.number,
                     text=chunk.text, content_hash=digest, embedding=vector)
                     for point_id, chunk, vector in zip(ids, chunks, vectors)])
    await session.commit()
    # The committed PostgreSQL state is authoritative; failed sync can be retried.
    try:
        await reconcile_qdrant(session)
    except Exception as exc:
        raise ReconciliationError("Index committed to PostgreSQL; retry Qdrant reconciliation") from exc
    return len(chunks)


async def reconcile_qdrant(session: AsyncSession) -> dict[str, int]:
    """Rebuild missing and stale Qdrant points from PostgreSQL, serialized across workers."""
    await session.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": SYNC_LOCK_ID})
    # Hold share locks until the transaction ends so CRUD cannot change the snapshot mid-sync.
    await session.execute(select(Document.id).with_for_update(read=True))
    rows = (await session.execute(select(DocumentChunk, Document).join(Document).limit(MAX_CHUNKS + 1))).all()
    if len(rows) > MAX_CHUNKS:
        raise ValueError("The local synchronization limit is 10000 chunks")
    points = [qm.PointStruct(id=str(chunk.id), vector=[float(value) for value in chunk.embedding],
                            payload={"document_id": str(document.id), "owner_id": document.owner_id})
              for chunk, document in rows if chunk.content_hash == content_hash(document.content)]
    expected = {str(point.id) for point in points}
    client = AsyncQdrantClient(url=get_settings().qdrant_url)
    try:
        if not await client.collection_exists(COLLECTION):
            await client.create_collection(COLLECTION, vectors_config=qm.VectorParams(size=384, distance=qm.Distance.COSINE))
        for start in range(0, len(points), 128):
            await client.upsert(COLLECTION, points=points[start:start + 128], wait=True)
        present: set[str] = set()
        offset = None
        while True:
            page, offset = await client.scroll(COLLECTION, limit=256, offset=offset, with_payload=False, with_vectors=False)
            present.update(str(point.id) for point in page)
            if offset is None:
                break
        stale = list(present - expected)
        for start in range(0, len(stale), 128):
            await client.delete(COLLECTION, points_selector=qm.PointIdsList(points=stale[start:start + 128]), wait=True)
        return {"active": len(expected), "removed": len(stale)}
    finally:
        await client.close()


@instrument_operation('rag_search')
async def search(session: AsyncSession, query: str, limit: int, backend: str = "pgvector", mode: str = "hybrid", rerank: bool = False, *, owner_id: str) -> list[dict]:
    if backend == "qdrant":
        try:
            await reconcile_qdrant(session)
        except Exception as exc:
            raise ReconciliationError("Qdrant reconciliation failed") from exc
    vector = (await run_in_threadpool(lambda: get_embedder().encode([query]).tolist()))[0]
    rows = (await session.execute(select(DocumentChunk, Document).join(Document).where(Document.owner_id == owner_id).limit(MAX_CHUNKS + 1))).all()
    if len(rows) > MAX_CHUNKS:
        raise ValueError("The local BM25 corpus limit is 10000 chunks")
    valid = {str(chunk.id): (chunk, document) for chunk, document in rows
             if chunk.content_hash == content_hash(document.content)}
    if not valid:
        return []
    if backend == "qdrant":
        client = AsyncQdrantClient(url=get_settings().qdrant_url)
        try:
            result = await client.query_points(COLLECTION, query=vector, query_filter=qm.Filter(must=[qm.FieldCondition(key="owner_id", match=qm.MatchValue(value=owner_id))]), limit=min(1000, len(rows)), with_payload=False)
        finally:
            await client.close()
        dense = [str(point.id) for point in result.points if str(point.id) in valid]
    elif backend == "pgvector":
        ordered = (await session.scalars(select(DocumentChunk.id).join(Document).where(Document.owner_id == owner_id).order_by(DocumentChunk.embedding.cosine_distance(vector)).limit(MAX_CHUNKS))).all()
        dense = [str(item) for item in ordered if str(item) in valid]
    else:
        raise ValueError("Unknown dense backend")

    return await run_in_threadpool(rerank_hybrid, query, valid, dense, limit, mode, rerank)
