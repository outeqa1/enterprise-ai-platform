"""HTTP routes for documents."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app import repository
from app.agents.auth import authenticate
from app.database import get_session
from app.models import Document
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


@router.get("/{document_id}", response_model=DocumentRead)
async def get_document(document_id: UUID, session: Session, owner: Owner) -> Document:
    return await find_document(document_id, session, owner)


@router.put("/{document_id}", response_model=DocumentRead)
async def update_document(document_id: UUID, data: DocumentUpdate, session: Session, owner: Owner) -> Document:
    return await repository.update_document(session, await find_document(document_id, session, owner), data)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(document_id: UUID, session: Session, owner: Owner) -> Response:
    await repository.delete_document(session, await find_document(document_id, session, owner))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
