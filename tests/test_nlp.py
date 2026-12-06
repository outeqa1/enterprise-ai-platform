"""Проверки маски, косинуса и HTTP-интерфейса без загрузки модели."""

import pytest
import torch
from fastapi.testclient import TestClient

from app.main import app
from app.nlp.embeddings import cosine_similarity, masked_mean_pool
from app.nlp import routes


def test_pooling_ignores_padding() -> None:
    tokens = torch.tensor([[[1.0, 0.0], [3.0, 2.0], [100.0, 100.0]]])
    mask = torch.tensor([[1, 1, 0]])
    assert torch.allclose(masked_mean_pool(tokens, mask), torch.tensor([[2.0, 1.0]]))


def test_cosine_similarity() -> None:
    assert cosine_similarity(torch.tensor([1.0, 0.0]), torch.tensor([1.0, 0.0])) == pytest.approx(1.0)
    assert cosine_similarity(torch.tensor([1.0, 0.0]), torch.tensor([0.0, 1.0])) == pytest.approx(0.0)


def test_nlp_endpoints(monkeypatch: pytest.MonkeyPatch) -> None:
    class FakeEmbedder:
        def encode(self, texts: list[str]) -> torch.Tensor:
            return torch.tensor([[1.0, 0.0] for _ in texts])

    monkeypatch.setattr(routes, "get_embedder", lambda: FakeEmbedder())
    with TestClient(app) as client:
        assert client.post("/nlp/embeddings", json={"text": "Сәлем"}).json() == {"embedding": [1.0, 0.0]}
        response = client.post("/nlp/similarity", json={"text_a": "Привет", "text_b": "Hello"})
        assert response.status_code == 200
        assert response.json()["cosine_similarity"] == pytest.approx(1.0)
        assert client.post("/nlp/embeddings", json={"text": ""}).status_code == 422


def test_missing_embedding_model(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing():
        raise OSError("No local model")

    monkeypatch.setattr(routes, "get_embedder", missing)
    with TestClient(app) as client:
        assert client.post("/nlp/embeddings", json={"text": "test"}).status_code == 503


def test_neural_training_and_checkpoint(tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:
    from pathlib import Path
    from app.nlp import training

    class FakeEmbedder:
        def encode(self, texts: list[str]) -> torch.Tensor:
            return torch.tensor([[float(len(text) % 7), float(len(text) % 11), 1.0] for text in texts])

    monkeypatch.setattr(training, "get_embedder", lambda: FakeEmbedder())
    results = training.train_and_compare_neural(Path("data/corporate_documents.csv"), tmp_path / "net.pt", tmp_path / "ml.joblib")
    assert set(results) == {"logistic_regression", "gradient_boosting", "neural_classifier"}
    saved = torch.load(tmp_path / "net.pt", weights_only=True)
    assert len(saved["classes"]) == 3
    assert all(0 <= score <= 1 for score in results["neural_classifier"].values())


def test_local_multilingual_model_when_available() -> None:
    from app.nlp.embeddings import Embedder, MODEL_DIR

    if not (MODEL_DIR / "model.safetensors").is_file():
        pytest.skip("Download the approved model to run this integration test")
    embedder = Embedder(device=torch.device("cpu"))
    texts = ["Сотрудник подал заявление на отпуск", "Қызметкер демалысқа өтініш берді", "An employee requested leave"]
    tokens = embedder.tokenizer(texts, padding=True, truncation=True, max_length=128, return_tensors="pt")
    assert tokens["input_ids"].shape == tokens["attention_mask"].shape
    assert (tokens["attention_mask"] == 0).any()
    vectors = embedder.encode(texts)
    assert vectors.shape == (3, 384)
    assert torch.isfinite(vectors).all()
    assert torch.allclose(torch.linalg.vector_norm(vectors, dim=1), torch.ones(3), atol=1e-5)
    assert cosine_similarity(vectors[0], vectors[0]) == pytest.approx(1, abs=1e-5)
