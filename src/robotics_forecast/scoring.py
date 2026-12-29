"""Score forecasts against outcomes."""

import csv
import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import numpy as np

OUTCOMES = ("1", "0", "void")
MODEL_SUFFIXES = ("baseline", "supply", "causal")
BINS = 5
MIN_CALIBRATION = 20  # resolved questions before a calibration table is shown
MIN_BREAKDOWN = 10  # resolved questions before a subset gets its own score
MIN_GROUPS = 5  # independent groups before an interval is shown
DRAWS = 10_000


def split_id(key: str) -> tuple[str, str | None]:
    """Split F13-causal into its question and model. A judged forecast has none."""
    question, sep, model = key.partition("-")
    return question, (model if sep else None)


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


def log_score(probability: float, outcome: int) -> float:
    """Surprise at the outcome. Lower is better, and always saying 50% gives 0.69."""
    if not 0 < probability < 1 or isinstance(outcome, bool) or outcome not in (0, 1):
        raise ValueError("probability must be between 0 and 1 and outcome 0 or 1")
    return -math.log(probability if outcome else 1 - probability)


@dataclass(frozen=True)
class Scored:
    """One forecaster's record on one resolved question."""

    question: str
    model: str | None  # None for a judged forecast
    group: str
    history: tuple[tuple[date, float], ...]  # forecasts made before `known`
    known: date
    outcome: int

    @property
    def probability(self) -> float:
        return self.history[-1][1]

    @property
    def brier(self) -> float:
        return brier(self.probability, self.outcome)

    @property
    def log(self) -> float:
        return log_score(self.probability, self.outcome)

    @property
    def time_weighted(self) -> float:
        """Average daily Brier score from the first forecast to the answer."""
        ends = [day for day, _ in self.history[1:]] + [self.known]
        total = sum(
            brier(p, self.outcome) * (end - start).days
            for (start, p), end in zip(self.history, ends, strict=True)
        )
        return total / (self.known - self.history[0][0]).days

    def on(self, day: date) -> float | None:
        """The forecast in force on a day."""
        past = [p for made, p in self.history if made <= day]
        return past[-1] if past else None


def collect(
    predictions: list[dict],
    resolutions: list[dict],
    questions: list[dict] | None = None,
) -> list[Scored]:
    """Every forecast that can be scored. Voided questions are left out."""
    groups = {q["id"]: q["group"] for q in questions or []}
    rows = defaultdict(list)
    for p in predictions:
        rows[p["id"]].append((date.fromisoformat(p["date"]), float(p["probability"])))
    found = []
    for key, resolved in latest_resolutions(resolutions).items():
        if resolved["outcome"] == "void":
            continue
        known = date.fromisoformat(resolved["known_on"])
        for model in (None, *MODEL_SUFFIXES):
            made = rows.get(f"{key}-{model}" if model else key, [])
            history = tuple(sorted(r for r in made if r[0] < known))
            if history:
                found.append(
                    Scored(
                        key,
                        model,
                        groups.get(key, key),
                        history,
                        known,
                        int(resolved["outcome"]),
                    )
                )
            elif model is None:
                raise ValueError(f"no prediction for {key} before it was known")
    return found


def score(predictions: list[dict], resolutions: list[dict]) -> dict[str, float]:
    """Brier score of the last judged forecast made before each answer was known."""
    return {
        s.question: s.brier
        for s in collect(predictions, resolutions)
        if s.model is None
    }


def bucket(probability: float) -> int:
    return min(BINS - 1, int(probability * BINS + 1e-9))


def calibration(pairs: list[tuple[float, int]]) -> list[tuple[float, float, int]]:
    """Mean forecast, share that happened and count, for each occupied bucket."""
    buckets = defaultdict(list)
    for p, o in pairs:
        buckets[bucket(p)].append((p, o))
    return [
        (
            sum(p for p, _ in group) / len(group),
            sum(o for _, o in group) / len(group),
            len(group),
        )
        for _, group in sorted(buckets.items())
    ]


def decompose(pairs: list[tuple[float, int]]) -> dict[str, float]:
    """Murphy's split of the mean Brier score.

    score = reliability - resolution + uncertainty + within. The last term is
    left over because forecasts in one bucket differ. It is zero if they do not.
    """
    if not pairs:
        raise ValueError("at least one forecast is required")
    n = len(pairs)
    rate = sum(o for _, o in pairs) / n
    table = calibration(pairs)
    reliability = sum(k * (p - o) ** 2 for p, o, k in table) / n
    resolution = sum(k * (o - rate) ** 2 for _, o, k in table) / n
    uncertainty = rate * (1 - rate)
    mean = sum(brier(p, o) for p, o in pairs) / n
    return {
        "score": mean,
        "reliability": reliability,
        "resolution": resolution,
        "uncertainty": uncertainty,
        "within": mean - (reliability - resolution + uncertainty),
    }


def interval(values: list[float], groups: list[str]) -> tuple[float, float] | None:
    """90% bootstrap interval for a mean, resampling whole groups of questions.

    Linked questions count as one draw. Returns None with too few groups.
    """
    totals: dict[str, list[float]] = defaultdict(lambda: [0.0, 0.0])
    for value, group in zip(values, groups, strict=True):
        totals[group][0] += value
        totals[group][1] += 1
    if len(totals) < MIN_GROUPS:
        return None
    table = np.array(list(totals.values()))
    picks = np.random.default_rng(0).integers(0, len(table), (DRAWS, len(table)))
    sums = table[picks].sum(axis=1)
    low, high = np.percentile(sums[:, 0] / sums[:, 1], [5, 95])
    return float(low), float(high)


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
