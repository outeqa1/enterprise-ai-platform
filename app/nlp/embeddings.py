"""Локальная загрузка и получение мультиязычных эмбеддингов."""

from functools import lru_cache
from pathlib import Path
from threading import Lock

import torch
import torch.nn.functional as F
from transformers import AutoModel, AutoTokenizer

MODEL_ID = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
MODEL_DIR = Path("models/paraphrase-multilingual-MiniLM-L12-v2")
MODEL_REVISION = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"
MAX_LENGTH = 128


def select_device() -> torch.device:
    return torch.device("cuda" if torch.cuda.is_available() else "cpu")


def masked_mean_pool(token_embeddings: torch.Tensor, attention_mask: torch.Tensor) -> torch.Tensor:
    mask = attention_mask.unsqueeze(-1).to(token_embeddings.dtype)
    return (token_embeddings * mask).sum(dim=1) / mask.sum(dim=1).clamp(min=1e-9)


class Embedder:
    def __init__(self, model_id: str = str(MODEL_DIR), device: torch.device | None = None) -> None:
        self.device = device or select_device()
        # Web/API requests must never cause an implicit download.
        self.tokenizer = AutoTokenizer.from_pretrained(model_id, local_files_only=True)
        self.model = AutoModel.from_pretrained(model_id, local_files_only=True, use_safetensors=True).to(self.device)
        self.model.eval()
        self.lock = Lock()

    def encode(self, texts: list[str], batch_size: int = 8) -> torch.Tensor:
        vectors = []
        with self.lock, torch.inference_mode():
            for offset in range(0, len(texts), batch_size):
                tokens = self.tokenizer(texts[offset:offset + batch_size], padding=True, truncation=True,
                                        max_length=MAX_LENGTH, return_tensors="pt")
                tokens = {key: value.to(self.device) for key, value in tokens.items()}
                outputs = self.model(**tokens)
                pooled = masked_mean_pool(outputs.last_hidden_state, tokens["attention_mask"])
                vectors.append(F.normalize(pooled, p=2, dim=1).cpu())
        return torch.cat(vectors, dim=0)


@lru_cache(maxsize=1)
def get_embedder() -> Embedder:
    return Embedder()


def cosine_similarity(left: torch.Tensor, right: torch.Tensor) -> float:
    return float(F.cosine_similarity(left.unsqueeze(0), right.unsqueeze(0)).item())
