"""HTTP API entry point."""

from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import Depends, FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST

from app.database import get_engine
from app.routes import router
from app.ml.routes import router as classification_router
from app.nlp.routes import router as nlp_router
from app.llm.routes import router as chat_router
from app.llm.conversations import router as conversations_router
from app.rag.routes import router as rag_router
from app.agents.routes import router as agents_router
from app.security import require_access
from app.observability import metrics_bytes, observe_request


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    if get_engine.cache_info().currsize:
        await get_engine().dispose()
        get_engine.cache_clear()

app = FastAPI(title="Enterprise AI Platform", lifespan=lifespan)
app.middleware("http")(observe_request)
for protected_router in (router, classification_router, nlp_router, chat_router, conversations_router, rag_router, agents_router):
    app.include_router(protected_router, dependencies=[Depends(require_access)])


@app.get("/health")
async def health() -> dict[str, str]:
    """Check whether the application responds to HTTP requests."""
    return {"status": "ok"}


@app.get("/metrics", dependencies=[Depends(require_access)], include_in_schema=False)
async def metrics() -> Response:
    return Response(metrics_bytes(), headers={"Content-Type": CONTENT_TYPE_LATEST})
