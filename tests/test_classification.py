"""Test classifier training, persistence, and HTTP endpoints."""

from pathlib import Path

import joblib
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.ml.training import train_and_compare
from app.ml.training import split_dataset


@pytest.fixture(scope="module")
def trained_model(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("models") / "model.joblib"
    metrics = train_and_compare(Path("data/corporate_documents.csv"), path)
    assert set(metrics) == {"logistic_regression", "gradient_boosting"}
    for values in metrics.values():
        assert set(values) == {"accuracy", "precision_macro", "recall_macro", "f1_macro", "en_accuracy", "ru_accuracy"}
        assert all(0 <= value <= 1 for value in values.values())
    return path


def test_model_round_trip(trained_model: Path) -> None:
    model = joblib.load(trained_model)
    assert all(label in {"finance", "hr", "it"} for label in model.predict(["отпуск сотрудника", "employee leave request"]))


def test_split_covers_both_languages_without_overlap() -> None:
    train_text, test_text, train_labels, test_labels = split_dataset(Path("data/corporate_documents.csv"))
    assert set(train_text).isdisjoint(set(test_text))
    for texts, labels in ((train_text, train_labels), (test_text, test_labels)):
        for has_cyrillic in (True, False):
            mask = texts.str.contains(r"[А-Яа-яЁё]", regex=True) == has_cyrillic
            assert set(labels[mask]) == {"finance", "hr", "it"}


def test_classification_endpoint(trained_model: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MODEL_PATH", str(trained_model))
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            response = client.post("/classification", json={"text": "отпуск сотрудника"})
            assert response.status_code == 200
            assert response.json()["label"] in {"finance", "hr", "it"}
            assert client.post("/classification", json={"text": ""}).status_code == 422
    finally:
        get_settings.cache_clear()


def test_classifier_not_trained(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("MODEL_PATH", str(tmp_path / "missing.joblib"))
    get_settings.cache_clear()
    try:
        with TestClient(app) as client:
            assert client.post("/classification", json={"text": "текст"}).status_code == 503
    finally:
        get_settings.cache_clear()
