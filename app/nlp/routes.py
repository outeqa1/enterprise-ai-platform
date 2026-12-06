"""HTTP API для эмбеддингов и семантического сравнения."""

from pathlib import Path

import torch
from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field

from app.nlp.embeddings import cosine_similarity, get_embedder
from app.nlp.training import NeuralClassifier

router = APIRouter(prefix="/nlp", tags=["nlp"])


class TextRequest(BaseModel):
    text: str = Field(min_length=1, max_length=20000)


class CompareRequest(BaseModel):
    text_a: str = Field(min_length=1, max_length=20000)
    text_b: str = Field(min_length=1, max_length=20000)


def embed(texts: list[str]) -> list[list[float]]:
    try:
        return get_embedder().encode(texts).tolist()
    except OSError as exc:
        raise HTTPException(status_code=503, detail="Embedding model is not available locally") from exc


@router.post("/embeddings")
async def embeddings(data: TextRequest) -> dict[str, list[float]]:
    vectors = await run_in_threadpool(embed, [data.text])
    return {"embedding": vectors[0]}


@router.post("/similarity")
async def similarity(data: CompareRequest) -> dict[str, float]:
    def compare() -> float:
        try:
            vectors = get_embedder().encode([data.text_a, data.text_b])
        except OSError as exc:
            raise HTTPException(status_code=503, detail="Embedding model is not available locally") from exc
        return cosine_similarity(vectors[0], vectors[1])

    return {"cosine_similarity": await run_in_threadpool(compare)}


@router.post("/classify")
async def classify(data: TextRequest) -> dict[str, str]:
    def predict() -> str:
        path = Path("artifacts/neural_classifier.pt")
        if not path.is_file():
            raise HTTPException(status_code=503, detail="Neural classifier is not trained")
        try:
            vector = get_embedder().encode([data.text])
        except OSError as exc:
            raise HTTPException(status_code=503, detail="Embedding model is not available locally") from exc
        saved = torch.load(path, map_location="cpu", weights_only=True)
        model = NeuralClassifier(saved["input_size"], len(saved["classes"]))
        model.load_state_dict(saved["state_dict"])
        model.eval()
        with torch.inference_mode():
            index = model(vector).argmax(dim=1).item()
        return saved["classes"][index]

    return {"label": await run_in_threadpool(predict)}
