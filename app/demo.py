"""Import the fictional Orion workspace without claiming personal documents."""
import hashlib
import json
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from sqlalchemy import delete, or_, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.auth import authenticate
from app.database import get_session
from app.demo_models import DemoDocument
from app.models import Document
from app.rag.ingestion import extract_pages
from app.rag.models import DocumentChunk, SourcePage
from app.rag.service import ReconciliationError, content_hash, index_document, reconcile_qdrant

router = APIRouter(prefix='/demo', tags=['demo'])
DATA = Path(__file__).resolve().parent.parent / 'data' / 'orion_demo'
Session = Annotated[AsyncSession, Depends(get_session)]
Owner = Annotated[str, Depends(authenticate)]


def load_corpus() -> list[tuple[dict, bytes]]:
    manifest = json.loads((DATA / 'manifest.json').read_text(encoding='utf-8'))
    return [(entry, (DATA / Path(entry['filename']).name).read_bytes()) for entry in manifest]


@router.post('/workspace')
async def load_workspace(session: Session, owner: Owner) -> dict:
    imported = indexed = skipped = 0
    for item, data in await run_in_threadpool(load_corpus):
        pages = await run_in_threadpool(extract_pages, item['filename'], data)
        content = '\n\n'.join(page.text for page in pages)
        digest = hashlib.sha256(data).hexdigest()
        await session.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:owner, 2))'), {'owner': owner})
        document = await session.scalar(select(Document).join(DemoDocument).where(DemoDocument.owner_id == owner, DemoDocument.demo_key == item['key'], Document.owner_id == owner))
        if document is None:
            duplicate = await session.scalar(select(Document.id).where(Document.owner_id == owner, or_(Document.upload_sha256 == digest, Document.content == content)).limit(1))
            if duplicate:
                skipped += 1
                await session.commit()
                continue
            document = Document(title='[DEMO] ' + item['filename'], source=item['filename'], content=content, owner_id=owner, upload_sha256=digest)
            session.add(document)
            await session.flush()
            session.add(DemoDocument(document_id=document.id, owner_id=owner, demo_key=item['key']))
            session.add_all([SourcePage(document_id=document.id, ordinal=i, page_number=p.number, text=p.text) for i,p in enumerate(pages)])
            await session.commit()
            imported += 1
        document_id = document.id
        hashes = (await session.scalars(select(DocumentChunk.content_hash).where(DocumentChunk.document_id == document_id))).all()
        if hashes and all(h == content_hash(document.content) for h in hashes):
            await session.commit()
            continue
        try:
            await index_document(session, document_id, 80, 12, owner)
        except (ValueError, LookupError, ReconciliationError) as exc:
            raise HTTPException(status_code=503, detail='Demo import incomplete; retry to resume indexing') from exc
        indexed += 1
    return {'imported': imported, 'indexed': indexed, 'skipped_personal_duplicates': skipped}


@router.delete('/workspace')
async def remove_workspace(session: Session, owner: Owner) -> dict:
    await session.execute(text('SELECT pg_advisory_xact_lock(hashtextextended(:owner, 2))'), {'owner': owner})
    ids = select(DemoDocument.document_id).where(DemoDocument.owner_id == owner)
    result = await session.execute(delete(Document).where(Document.owner_id == owner, Document.id.in_(ids)))
    await session.commit()
    try:
        await reconcile_qdrant(session)
    except Exception as exc:
        raise HTTPException(status_code=503, detail='Demo documents removed; retry Qdrant reconciliation') from exc
    return {'removed': result.rowcount}
