"""HTTP API entry point."""

from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import Depends, FastAPI, Request, Response
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST

from app.database import get_engine
from app.routes import router
from app.ml.routes import router as classification_router
from app.nlp.routes import router as nlp_router
from app.llm.routes import router as chat_router
from app.llm.conversations import router as conversations_router
from app.rag.routes import router as rag_router
from app.demo import router as demo_router
from app.agents.routes import router as agents_router
from app.agents.session_routes import router as session_router
from app.security import require_access
from app.observability import metrics_bytes, observe_request
from app.agents.sessions import COOKIE_NAME


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    if get_engine.cache_info().currsize:
        await get_engine().dispose()
        get_engine.cache_clear()

app = FastAPI(title="Enterprise AI Platform", lifespan=lifespan)
app.middleware("http")(observe_request)


@app.middleware('http')
async def protect_cookie_requests(request: Request, call_next):
    if request.method not in {'GET', 'HEAD', 'OPTIONS'} and request.cookies.get(COOKIE_NAME):
        origin = request.headers.get('origin')
        expected = f"{request.url.scheme}://{request.headers.get('host', '')}"
        if origin and origin != expected:
            return JSONResponse({'detail': 'Cross-origin request rejected'}, status_code=403)
    return await call_next(request)


app.include_router(session_router)
for protected_router in (router, classification_router, nlp_router, chat_router, conversations_router, rag_router, agents_router, demo_router):
    app.include_router(protected_router, dependencies=[Depends(require_access)])


@app.get("/health")
async def health() -> dict[str, str]:
    """Check whether the application responds to HTTP requests."""
    return {"status": "ok"}


@app.get("/metrics", dependencies=[Depends(require_access)], include_in_schema=False)
async def metrics() -> Response:
    return Response(metrics_bytes(), headers={"Content-Type": CONTENT_TYPE_LATEST})
