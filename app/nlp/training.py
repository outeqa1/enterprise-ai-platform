"""Train a neural classifier and compare models on the same split."""

import argparse
import json
from pathlib import Path

import numpy as np
import torch
from sklearn.metrics import accuracy_score, precision_recall_fscore_support
from sklearn.preprocessing import LabelEncoder
from torch import nn

from app.ml.training import split_dataset, train_and_compare
from app.nlp.embeddings import get_embedder, select_device


class NeuralClassifier(nn.Module):
    def __init__(self, input_size: int, num_classes: int) -> None:
        super().__init__()
        self.layers = nn.Sequential(nn.Linear(input_size, 64), nn.ReLU(), nn.Linear(64, num_classes))

    def forward(self, features: torch.Tensor) -> torch.Tensor:
        return self.layers(features)


def train_and_compare_neural(data_path: Path, output_path: Path, classic_model_path: Path) -> dict:
    train_texts, test_texts, train_labels, test_labels = split_dataset(data_path)
    embedder = get_embedder()
    train_vectors = embedder.encode(train_texts.tolist())
    test_vectors = embedder.encode(test_texts.tolist())
    encoder = LabelEncoder().fit(train_labels)
    device = select_device()
    torch.manual_seed(42)
    classifier = NeuralClassifier(train_vectors.shape[1], len(encoder.classes_)).to(device)
    optimizer = torch.optim.Adam(classifier.parameters(), lr=0.01)
    features = train_vectors.to(device)
    labels = torch.tensor(encoder.transform(train_labels), dtype=torch.long, device=device)
    classifier.train()
    for _ in range(100):
        optimizer.zero_grad()
        loss = nn.functional.cross_entropy(classifier(features), labels)
        loss.backward()
        optimizer.step()
    classifier.eval()
    with torch.inference_mode():
        predicted = classifier(test_vectors.to(device)).argmax(dim=1).cpu().numpy()
    actual = encoder.transform(test_labels)
    precision, recall, f1, _ = precision_recall_fscore_support(actual, predicted, average="macro", zero_division=0)
    results = train_and_compare(data_path, classic_model_path)
    results["neural_classifier"] = {
        "accuracy": float(accuracy_score(actual, predicted)), "precision_macro": float(precision),
        "recall_macro": float(recall), "f1_macro": float(f1),
    }
    languages = np.where(test_texts.str.contains(r"[А-Яа-яЁё]", regex=True), "ru", "en")
    for language in ("en", "ru"):
        mask = languages == language
        results["neural_classifier"][f"{language}_accuracy"] = float(accuracy_score(actual[mask], predicted[mask]))
    output_path.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"state_dict": {k: v.cpu() for k, v in classifier.state_dict().items()},
                "classes": encoder.classes_.tolist(), "input_size": train_vectors.shape[1]}, output_path)
    return results


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=Path("data/corporate_documents.csv"))
    parser.add_argument("--output", type=Path, default=Path("artifacts/neural_classifier.pt"))
    args = parser.parse_args()
    np.random.seed(42)
    print(json.dumps(train_and_compare_neural(args.data, args.output, Path("artifacts/document_classifier.joblib")), indent=2))


if __name__ == "__main__":
    main()
