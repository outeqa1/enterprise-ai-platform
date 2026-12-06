"""Точка входа HTTP API."""

from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI

from app.database import get_engine
from app.routes import router
from app.ml.routes import router as classification_router
from app.nlp.routes import router as nlp_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    if get_engine.cache_info().currsize:
        await get_engine().dispose()
        get_engine.cache_clear()

app = FastAPI(title="Enterprise AI Platform", lifespan=lifespan)
app.include_router(router)
app.include_router(classification_router)
app.include_router(nlp_router)


@app.get("/health")
async def health() -> dict[str, str]:
    """Проверить, что приложение отвечает на HTTP-запросы."""
    return {"status": "ok"}
