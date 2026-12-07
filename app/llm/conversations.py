"""Owner-scoped conversation persistence and streamed responses."""
import json
import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agents.auth import authenticate
from app.database import get_engine, get_session
from app.llm.models import Conversation, ConversationMessage
from app.llm.routes import get_provider
from app.llm.reasoning import final_answer_stream, visible_answer
from app.observability import measure_operation

router = APIRouter(prefix='/conversations', tags=['conversations'])
logger = logging.getLogger(__name__)
Owner = Annotated[str, Depends(authenticate)]
Session = Annotated[AsyncSession, Depends(get_session)]


class CreateConversation(BaseModel):
    title: str = Field(default='New chat', min_length=1, max_length=200)


class SendMessage(BaseModel):
    message: str = Field(min_length=1, max_length=8000)
    thinking: bool = False


class RenameConversation(BaseModel):
    title: str = Field(min_length=1, max_length=200)


async def owned(session: AsyncSession, conversation_id: UUID, owner: str) -> Conversation:
    item = await session.scalar(select(Conversation).where(Conversation.id == conversation_id, Conversation.owner_id == owner))
    if item is None:
        raise HTTPException(status_code=404, detail='Conversation not found')
    return item


@router.get('')
async def list_conversations(owner: Owner, session: Session) -> list[dict]:
    items = (await session.scalars(select(Conversation).where(Conversation.owner_id == owner).order_by(Conversation.created_at.desc()).limit(100))).all()
    return [{'id': item.id, 'title': item.title} for item in items]


@router.post('', status_code=201)
async def create_conversation(body: CreateConversation, owner: Owner, session: Session) -> dict:
    item = Conversation(owner_id=owner, title=body.title)
    session.add(item)
    await session.commit()
    return {'id': item.id, 'title': item.title}


@router.get('/{conversation_id}/messages')
async def messages(conversation_id: UUID, owner: Owner, session: Session) -> list[dict]:
    await owned(session, conversation_id, owner)
    items = (await session.scalars(select(ConversationMessage).where(ConversationMessage.conversation_id == conversation_id).order_by(ConversationMessage.created_at, ConversationMessage.id))).all()
    return [{'role': item.role, 'text': visible_answer(item.content) if item.role == 'assistant' else item.content} for item in items]


@router.delete('/{conversation_id}', status_code=204)
async def delete_conversation(conversation_id: UUID, owner: Owner, session: Session) -> Response:
    await session.delete(await owned(session, conversation_id, owner))
    await session.commit()
    return Response(status_code=204)


@router.patch('/{conversation_id}')
async def rename_conversation(conversation_id: UUID, body: RenameConversation, owner: Owner, session: Session) -> dict:
    item = await owned(session, conversation_id, owner)
    item.title = body.title.strip()
    if not item.title:
        raise HTTPException(status_code=422, detail='Title cannot be blank')
    await session.commit()
    return {'id': item.id, 'title': item.title}


@router.post('/{conversation_id}/stream')
async def stream_conversation(conversation_id: UUID, body: SendMessage, owner: Owner, session: Session) -> StreamingResponse:
    await owned(session, conversation_id, owner)

    async def events():
        factory = async_sessionmaker(get_engine(), expire_on_commit=False)
        async with get_engine().connect() as lock_connection:
            locked = await lock_connection.scalar(text('SELECT pg_try_advisory_xact_lock(hashtextextended(:id, 1))'), {'id': str(conversation_id)})
            if not locked:
                yield 'event: error\ndata: {"detail":"Conversation is busy"}\n\n'
                return
            try:
                async with factory() as db:
                    conversation = await owned(db, conversation_id, owner)
                    first = await db.scalar(select(ConversationMessage.id).where(ConversationMessage.conversation_id == conversation_id).limit(1))
                    if first is None and conversation.title in {'New chat', 'Новый чат'}:
                        conversation.title = body.message.strip().replace('\n', ' ')[:80] or conversation.title
                    db.add(ConversationMessage(conversation_id=conversation_id, role='user', content=body.message))
                    await db.commit()
                    previous = (await db.scalars(select(ConversationMessage).where(ConversationMessage.conversation_id == conversation_id).order_by(ConversationMessage.created_at.desc(), ConversationMessage.id.desc()).limit(20))).all()
                    history = [(item.role, visible_answer(item.content) if item.role == 'assistant' else item.content) for item in reversed(previous)]
                    parts = []
                    with measure_operation('llm_chat'):
                        async for part in final_answer_stream(get_provider().stream_history(history, thinking=body.thinking)):
                            parts.append(part)
                            yield f"data: {json.dumps({'token': part}, ensure_ascii=False)}\n\n"
                    db.add(ConversationMessage(conversation_id=conversation_id, role='assistant', content=''.join(parts)))
                    await db.commit()
                    yield 'event: done\ndata: {}\n\n'
            except Exception as exc:
                logger.warning('Conversation generation failed: %s', type(exc).__name__)
                yield 'event: error\ndata: {"detail":"Generation failed"}\n\n'

    return StreamingResponse(events(), media_type='text/event-stream')
