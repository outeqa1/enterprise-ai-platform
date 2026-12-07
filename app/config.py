"""Application settings from environment variables and the local .env file."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    model_path: Path = Path("artifacts/document_classifier.joblib")
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3:4b"
    qdrant_url: str = "http://127.0.0.1:6333"
    reranker_model_path: str = ""
    agent_users_json: str = "{}"
    request_limit_per_minute: int = Field(default=120, ge=1, le=10000)
    session_cookie_secure: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
