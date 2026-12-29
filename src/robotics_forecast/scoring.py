"""Score forecasts against outcomes."""

import csv
from datetime import date
from pathlib import Path

OUTCOMES = ("1", "0", "void")


def read_csv(path: Path | str) -> list[dict[str, str]]:
    with open(path, encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def brier(probability: float, outcome: int) -> float:
    """Squared error of a probability. Always answering 50% scores 0.25."""
    if not 0 <= probability <= 1 or isinstance(outcome, bool) or outcome not in (0, 1):
        raise ValueError("probability must be in [0, 1] and outcome 0 or 1")
    return (probability - outcome) ** 2


def latest_resolutions(resolutions: list[dict]) -> dict[str, dict]:
    """The current result of each question. A later row corrects an earlier one."""
    latest: dict[str, dict] = {}
    for row in resolutions:
        if row["outcome"] not in OUTCOMES:
            raise ValueError(f"outcome of {row['id']} must be 1, 0 or void")
        earlier = latest.get(row["id"])
        if earlier and earlier["recorded_on"] == row["recorded_on"]:
            raise ValueError(f"duplicate resolution for {row['id']}")
        if earlier is None or earlier["recorded_on"] < row["recorded_on"]:
            latest[row["id"]] = row
    return latest


def score(predictions: list[dict], resolutions: list[dict]) -> dict[str, float]:
    """Score the last prediction made before each answer could be known.

    Voided questions are left out.
    """
    scores: dict[str, float] = {}
    for question_id, resolved in latest_resolutions(resolutions).items():
        if resolved["outcome"] == "void":
            continue
        day = date.fromisoformat(resolved["known_on"])
        rows = [
            p
            for p in predictions
            if p["id"] == question_id and date.fromisoformat(p["date"]) < day
        ]
        if not rows:
            raise ValueError(f"no prediction for {question_id} before it was known")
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
