"""HTTP interface for the educational classifier."""

from pathlib import Path

import joblib
from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from app.config import get_settings

router = APIRouter(prefix="/classification", tags=["classification"])


class ClassificationRequest(BaseModel):
    text: str = Field(min_length=1, max_length=20000)


class ClassificationResponse(BaseModel):
    label: str


def classify_text(text: str, model_path: Path) -> str:
    model = joblib.load(model_path)
    return str(model.predict([text])[0])


@router.post("", response_model=ClassificationResponse)
async def classify(request: ClassificationRequest) -> ClassificationResponse:
    model_path = get_settings().model_path
    if not model_path.is_file():
        raise HTTPException(status_code=503, detail="Classifier is not trained")
    label = await run_in_threadpool(classify_text, request.text, model_path)
    return ClassificationResponse(label=label)
