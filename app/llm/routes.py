"""Chat endpoints for an explicitly configured local LLM provider."""

import json
import logging
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from app.config import get_settings
from app.llm.provider import LLMProvider, OllamaProvider
from app.llm.schemas import ChatRequest, ChatResponse, StructuredResponse, ToolResponse
from app.llm.reasoning import final_answer_stream

router = APIRouter(prefix="/chat", tags=["chat"])
logger = logging.getLogger(__name__)


def get_provider() -> LLMProvider:
    settings = get_settings()
    return OllamaProvider(settings.ollama_base_url, settings.ollama_model)


Provider = Annotated[LLMProvider, Depends(get_provider)]


@router.post("", response_model=ChatResponse)
async def chat(data: ChatRequest, provider: Provider) -> ChatResponse:
    try:
        return ChatResponse(answer=await provider.chat(data.message))
    except Exception as exc:
        logger.warning('Chat model call failed: %s', type(exc).__name__)
        raise HTTPException(status_code=502, detail="LLM provider request failed") from exc


@router.post("/structured", response_model=StructuredResponse)
async def structured(data: ChatRequest, provider: Provider) -> StructuredResponse:
    try:
        return await provider.structured(data.message)
    except Exception as exc:
        logger.warning('Structured model call failed: %s', type(exc).__name__)
        raise HTTPException(status_code=502, detail="LLM structured response failed") from exc


@router.post("/tools", response_model=ToolResponse)
async def chat_with_tools(data: ChatRequest, provider: Provider) -> ToolResponse:
    try:
        return await provider.chat_with_tool(data.message)
    except Exception as exc:
        logger.warning('Tool model call failed: %s', type(exc).__name__)
        raise HTTPException(status_code=502, detail="LLM tool request failed") from exc


@router.post("/stream")
async def stream(data: ChatRequest, provider: Provider) -> StreamingResponse:
    async def events() -> AsyncIterator[str]:
        try:
            async for token in final_answer_stream(provider.stream(data.message)):
                yield f"data: {json.dumps({'token': token}, ensure_ascii=False)}\n\n"
            yield 'event: done\ndata: {}\n\n'
        except Exception:
            yield 'event: error\ndata: {"detail":"LLM provider request failed"}\n\n'

    return StreamingResponse(events(), media_type="text/event-stream")
