"""Optional local cross-encoder reranker; never downloads model files."""

from functools import lru_cache
from typing import Protocol

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer


class Reranker(Protocol):
    def scores(self, query: str, passages: list[str]) -> list[float]: ...


class LocalCrossEncoder:
    def __init__(self, model_path: str) -> None:
        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
        self.tokenizer = AutoTokenizer.from_pretrained(model_path, local_files_only=True, trust_remote_code=False)
        self.model = AutoModelForSequenceClassification.from_pretrained(
            model_path, local_files_only=True, trust_remote_code=False, use_safetensors=True
        ).to(self.device).eval()

    def scores(self, query: str, passages: list[str]) -> list[float]:
        values = []
        with torch.inference_mode():
            for start in range(0, len(passages), 8):
                batch = passages[start:start + 8]
                tokens = self.tokenizer([query] * len(batch), batch, padding=True, truncation=True,
                                        max_length=256, return_tensors="pt").to(self.device)
                logits = self.model(**tokens).logits
                if logits.ndim != 2 or logits.shape[1] != 1:
                    raise ValueError("Reranker must return one relevance logit per passage")
                values.extend(float(item) for item in logits[:, 0].cpu())
        return values


@lru_cache(maxsize=1)
def get_reranker(model_path: str) -> LocalCrossEncoder:
    return LocalCrossEncoder(model_path)
