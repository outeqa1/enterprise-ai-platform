"""Точка входа HTTP API."""

from fastapi import FastAPI

app = FastAPI(title="Enterprise AI Platform")


@app.get("/health")
async def health() -> dict[str, str]:
    """Проверить, что приложение отвечает на HTTP-запросы."""
    return {"status": "ok"}
