"""HTTP routes for documents."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import delete, func, select
from pydantic import BaseModel, Field

from app import repository
from app.agents.auth import authenticate
from app.database import get_session
from app.models import Document
from app.demo_models import DemoDocument
from app.rag.models import DocumentChunk
from app.rag.service import content_hash, reconcile_qdrant
from app.schemas import DocumentCreate, DocumentRead, DocumentUpdate

router = APIRouter(prefix="/documents", tags=["documents"])
Session = Annotated[AsyncSession, Depends(get_session)]
Owner = Annotated[str, Depends(authenticate)]


async def find_document(document_id: UUID, session: Session, owner: str) -> Document:
    document = await repository.get_document(session, document_id, owner)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return document


@router.post("", response_model=DocumentRead, status_code=status.HTTP_201_CREATED)
async def create_document(data: DocumentCreate, session: Session, owner: Owner) -> Document:
    return await repository.create_document(session, data, owner)


@router.get("", response_model=list[DocumentRead])
async def list_documents(session: Session, owner: Owner, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=100)) -> list[Document]:
    return await repository.list_documents(session, offset, limit, owner)


class DeleteSelection(BaseModel):
    ids: list[UUID] = Field(min_length=1, max_length=100)


class LibraryItem(DocumentRead):
    status: Literal["indexed", "stale", "not_indexed"]


class LibraryPage(BaseModel):
    items: list[LibraryItem]
    demo_count: int
    has_more: bool


@router.get("/library", response_model=LibraryPage)
async def library(session: Session, owner: Owner, offset: int = Query(0, ge=0)) -> dict:
    documents = await repository.list_documents(session, offset, 101, owner)
    page = documents[:100]
    hashes = (await session.execute(select(DocumentChunk.document_id, DocumentChunk.content_hash)
              .where(DocumentChunk.document_id.in_([doc.id for doc in page])).distinct())).all()
    by_id: dict[UUID, set[str]] = {}
    for document_id, digest in hashes:
        by_id.setdefault(document_id, set()).add(digest)
    items = []
    for doc in page:
        status = 'not_indexed'
        if doc.id in by_id:
            status = 'indexed' if by_id[doc.id] == {content_hash(doc.content)} else 'stale'
        items.append({**DocumentRead.model_validate(doc).model_dump(), 'status': status})
    count = await session.scalar(select(func.count()).select_from(DemoDocument).where(DemoDocument.owner_id == owner))
    return {'items': items, 'demo_count': count, 'has_more': len(documents) > len(page)}


async def remove_selected(ids: list[UUID], session: AsyncSession, owner: str) -> None:
    owned = select(Document.id).where(Document.owner_id == owner, Document.id.in_(ids))
    locked = set(await session.scalars(owned.order_by(Document.id).with_for_update()))
    if locked != set(ids):
        raise HTTPException(status_code=404, detail="Document not found")
    indexed = await session.scalar(select(DocumentChunk.id).where(DocumentChunk.document_id.in_(locked)).limit(1))
    await session.execute(delete(Document).where(Document.owner_id == owner, Document.id.in_(locked)))
    await session.commit()
    if indexed:
        try:
            await reconcile_qdrant(session)
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Documents removed; retry Qdrant reconciliation") from exc


@router.post("/bulk-delete", status_code=204)
async def bulk_delete(body: DeleteSelection, session: Session, owner: Owner) -> Response:
    await remove_selected(body.ids, session, owner)
    return Response(status_code=204)


@router.get("/{document_id}", response_model=DocumentRead)
async def get_document(document_id: UUID, session: Session, owner: Owner) -> Document:
    return await find_document(document_id, session, owner)


@router.put("/{document_id}", response_model=DocumentRead)
async def update_document(document_id: UUID, data: DocumentUpdate, session: Session, owner: Owner) -> Document:
    return await repository.update_document(session, await find_document(document_id, session, owner), data)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(document_id: UUID, session: Session, owner: Owner) -> Response:
    await remove_selected([document_id], session, owner)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
