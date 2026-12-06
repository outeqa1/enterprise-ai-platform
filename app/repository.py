"""Операции с документами; HTTP-уровень не зависит от SQL-запросов."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Document
from app.schemas import DocumentCreate, DocumentUpdate


async def create_document(session: AsyncSession, data: DocumentCreate) -> Document:
    document = Document(**data.model_dump())
    session.add(document)
    await session.commit()
    await session.refresh(document)
    return document


async def list_documents(session: AsyncSession, offset: int, limit: int) -> list[Document]:
    result = await session.scalars(select(Document).order_by(Document.created_at, Document.id).offset(offset).limit(limit))
    return list(result)


async def get_document(session: AsyncSession, document_id: UUID) -> Document | None:
    return await session.get(Document, document_id)


async def update_document(session: AsyncSession, document: Document, data: DocumentUpdate) -> Document:
    for key, value in data.model_dump().items():
        setattr(document, key, value)
    await session.commit()
    await session.refresh(document)
    return document


async def delete_document(session: AsyncSession, document: Document) -> None:
    await session.delete(document)
    await session.commit()
