"""Binary-relevance retrieval metrics with explicit empty-set behavior."""

import math


def retrieval_metrics(retrieved: list[str], relevant: set[str], k: int) -> dict[str, float]:
    if k <= 0:
        raise ValueError("k must be positive")
    ranked = retrieved[:k]
    seen: set[str] = set()
    hits = []
    for item in ranked:
        hit = item in relevant and item not in seen
        hits.append(int(hit))
        seen.add(item)
    dcg = sum(hit / math.log2(rank + 2) for rank, hit in enumerate(hits))
    ideal = sum(1 / math.log2(rank + 2) for rank in range(min(len(relevant), k)))
    return {
        "precision_at_k": sum(hits) / k,
        "recall_at_k": sum(hits) / len(relevant) if relevant else 0.0,
        "mrr_at_k": next((1 / (i + 1) for i, hit in enumerate(hits) if hit), 0.0),
        "ndcg_at_k": dcg / ideal if ideal else 0.0,
    }


def evaluate_retrieval(cases: list[tuple[list[str], set[str]]], k: int) -> dict[str, float]:
    """Average per-query precision, recall, reciprocal rank, and nDCG."""
    if not cases:
        raise ValueError("At least one evaluation case is required")
    measurements = [retrieval_metrics(ranked, relevant, k) for ranked, relevant in cases]
    return {key: sum(item[key] for item in measurements) / len(measurements) for key in measurements[0]}
