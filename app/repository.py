"""Document operations independent of the HTTP layer."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Document
from app.schemas import DocumentCreate, DocumentUpdate


async def create_document(session: AsyncSession, data: DocumentCreate, owner_id: str) -> Document:
    document = Document(**data.model_dump(), owner_id=owner_id)
    session.add(document)
    await session.commit()
    await session.refresh(document)
    return document


async def list_documents(session: AsyncSession, offset: int, limit: int, owner_id: str) -> list[Document]:
    result = await session.scalars(select(Document).where(Document.owner_id == owner_id).order_by(Document.created_at, Document.id).offset(offset).limit(limit))
    return list(result)


async def get_document(session: AsyncSession, document_id: UUID, owner_id: str) -> Document | None:
    return await session.scalar(select(Document).where(Document.id == document_id, Document.owner_id == owner_id))


async def update_document(session: AsyncSession, document: Document, data: DocumentUpdate) -> Document:
    if data.content != document.content:
        document.upload_sha256 = None
    for key, value in data.model_dump().items():
        setattr(document, key, value)
    await session.commit()
    await session.refresh(document)
    return document


async def delete_document(session: AsyncSession, document: Document) -> None:
    await session.delete(document)
    await session.commit()
