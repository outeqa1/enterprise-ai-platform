"""HTTP API entry point."""

from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import Depends, FastAPI

from app.database import get_engine
from app.routes import router
from app.ml.routes import router as classification_router
from app.nlp.routes import router as nlp_router
from app.llm.routes import router as chat_router
from app.rag.routes import router as rag_router
from app.agents.routes import router as agents_router
from app.security import require_access


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    if get_engine.cache_info().currsize:
        await get_engine().dispose()
        get_engine.cache_clear()

app = FastAPI(title="Enterprise AI Platform", lifespan=lifespan)
for protected_router in (router, classification_router, nlp_router, chat_router, rag_router, agents_router):
    app.include_router(protected_router, dependencies=[Depends(require_access)])


@app.get("/health")
async def health() -> dict[str, str]:
    """Check whether the application responds to HTTP requests."""
    return {"status": "ok"}
