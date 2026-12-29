"""Score forecasts against outcomes."""

import csv
from datetime import date
from pathlib import Path


def read_csv(path: Path | str) -> list[dict[str, str]]:
    with open(path, encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def brier(probability: float, outcome: int) -> float:
    """Squared error of a probability. Always answering 50% scores 0.25."""
    if not 0 <= probability <= 1 or outcome not in (0, 1):
        raise ValueError("probability must be in [0, 1] and outcome 0 or 1")
    return (probability - outcome) ** 2


def score(predictions: list[dict], resolutions: list[dict]) -> dict[str, float]:
    """Score the last prediction made before each question resolved."""
    scores = {}
    for resolved in resolutions:
        day = date.fromisoformat(resolved["resolved_on"])
        rows = [
            p
            for p in predictions
            if p["id"] == resolved["id"] and date.fromisoformat(p["date"]) < day
        ]
        if not rows:
            raise ValueError(f"no prediction for {resolved['id']} before it resolved")
        latest = max(rows, key=lambda p: p["date"])
        scores[resolved["id"]] = brier(
            float(latest["probability"]), int(resolved["outcome"])
        )
    return scores


def mean_absolute_percentage_error(rows: list[dict], column: str) -> float:
    """Average size of the relative error of one column against `actual`."""
    return sum(abs(float(r[column]) / float(r["actual"]) - 1) for r in rows) / len(rows)
