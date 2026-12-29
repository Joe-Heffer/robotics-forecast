"""Score forecasts against outcomes."""

import csv
from datetime import date
from pathlib import Path

import numpy as np


def read_csv(path: Path | str) -> list[dict[str, str]]:
    with open(path, encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def brier(probability: float, outcome: int) -> float:
    """Squared error of a probability. Always answering 50% scores 0.25."""
    if not 0 <= probability <= 1 or isinstance(outcome, bool) or outcome not in (0, 1):
        raise ValueError("probability must be in [0, 1] and outcome 0 or 1")
    return (probability - outcome) ** 2


def score(predictions: list[dict], resolutions: list[dict]) -> dict[str, float]:
    """Score the last prediction made before each question resolved."""
    scores: dict[str, float] = {}
    for resolved in resolutions:
        question_id = resolved["id"]
        if question_id in scores:
            raise ValueError(f"duplicate resolution for {question_id}")
        day = date.fromisoformat(resolved["resolved_on"])
        rows = [
            p
            for p in predictions
            if p["id"] == question_id and date.fromisoformat(p["date"]) < day
        ]
        if not rows:
            raise ValueError(f"no prediction for {question_id} before it resolved")
        latest = max(rows, key=lambda p: date.fromisoformat(p["date"]))
        scores[question_id] = brier(
            float(latest["probability"]), int(resolved["outcome"])
        )
    return scores


def mean_absolute_percentage_error(rows: list[dict], column: str) -> float:
    """Average size of the relative error of one column against `actual`."""
    if not rows:
        raise ValueError("at least one row is required")
    errors = []
    for row in rows:
        actual = float(row["actual"])
        if actual == 0:
            raise ValueError("actual must be non-zero")
        errors.append(abs(float(row[column]) / actual - 1))
    return sum(errors) / len(errors)


def crps(sample: np.ndarray, actual: float) -> float:
    """Continuous ranked probability score of a set of draws. Lower is better.

    With one draw it is the absolute error.
    """
    x = np.sort(np.asarray(sample, dtype=float))
    n = len(x)
    if n == 0:
        raise ValueError("sample must not be empty")
    spread = np.sum((2 * np.arange(1, n + 1) - n - 1) * x) / n**2
    return float(np.mean(np.abs(x - actual)) - spread)


def pinball(quantile: float, actual: float, level: float) -> float:
    """Loss of one forecast quantile. Lower is better."""
    gap = actual - quantile
    return float(max(level * gap, (level - 1) * gap))


def coverage(low: float, high: float, actual: float) -> bool:
    return bool(low <= actual <= high)
