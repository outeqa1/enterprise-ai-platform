"""Reproducible training and evaluation of educational models."""

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, precision_recall_fscore_support
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline


def split_dataset(dataset_path: Path) -> tuple[pd.Series, pd.Series, pd.Series, pd.Series]:
    data = pd.read_csv(dataset_path).dropna(subset=["text", "label"])
    data["text"] = data["text"].astype(str).str.strip()
    data["label"] = data["label"].astype(str).str.strip()
    data = data[(data["text"] != "") & (data["label"] != "")]
    if data["label"].nunique() < 2:
        raise ValueError("Dataset must contain at least two classes")

    language = np.where(data["text"].str.contains(r"[А-Яа-яЁё]", regex=True), "ru", "en")
    strata = data["label"] + ":" + language
    return train_test_split(data["text"], data["label"], test_size=0.25, stratify=strata, random_state=42)


def train_and_compare(dataset_path: Path, model_path: Path) -> dict[str, dict[str, float]]:
    texts_train, texts_test, labels_train, labels_test = split_dataset(dataset_path)
    estimators = {
        "logistic_regression": LogisticRegression(max_iter=1000, random_state=42),
        "gradient_boosting": GradientBoostingClassifier(random_state=42),
    }
    results: dict[str, dict[str, float]] = {}
    models: dict[str, Pipeline] = {}
    for name, estimator in estimators.items():
        # Fit the vectorizer within the pipeline on training data only.
        pipeline = Pipeline([
            ("tfidf", TfidfVectorizer(lowercase=True, strip_accents="unicode", ngram_range=(1, 2), sublinear_tf=True)),
            ("classifier", estimator),
        ])
        pipeline.fit(texts_train, labels_train)
        prediction = pipeline.predict(texts_test)
        precision, recall, f1, _ = precision_recall_fscore_support(
            labels_test, prediction, average="macro", zero_division=0
        )
        results[name] = {
            "accuracy": float(accuracy_score(labels_test, prediction)),
            "precision_macro": float(precision),
            "recall_macro": float(recall),
            "f1_macro": float(f1),
        }
        languages = np.where(texts_test.str.contains(r"[А-Яа-яЁё]", regex=True), "ru", "en")
        for language in ("en", "ru"):
            mask = languages == language
            results[name][f"{language}_accuracy"] = float(accuracy_score(labels_test[mask], prediction[mask]))
        models[name] = pipeline

    # Use a predetermined baseline; do not select a winner on the test set.
    model_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(models["logistic_regression"], model_path)
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Train document classifiers")
    parser.add_argument("--data", type=Path, default=Path("data/corporate_documents.csv"))
    parser.add_argument("--model", type=Path, default=Path("artifacts/document_classifier.joblib"))
    args = parser.parse_args()
    np.random.seed(42)
    print(json.dumps(train_and_compare(args.data, args.model), indent=2))


if __name__ == "__main__":
    main()
