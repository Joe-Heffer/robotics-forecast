"""Turn simulation runs into probabilities for questions in the forecast log.

Nothing here writes to the log. A person or an AI model reviews the figures and
adds the rows.
"""

import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from . import baseline, calibration, causal, decision, rivals

# Each model has a suffix, which its rows in the log add to the question's id.
MODELS = {
    "baseline": "Trend line",
    "supply": "Supply-only model",
    "causal": "Causal model",
}
SUFFIXES = {rivals.TREND: "baseline", rivals.SUPPLY: "supply", rivals.FULL: "causal"}
# A finite number of runs cannot support a probability of 0 or 1.
FLOOR = 0.01
MODEL_FILES = (
    "assumptions.yaml",
    "src/robotics_forecast/assumptions.py",
    "src/robotics_forecast/baseline.py",
    "src/robotics_forecast/causal.py",
)
HUMANOID, INDUSTRIAL, FULL = "humanoid", "industrial", "full"
OUTPUTS = {
    HUMANOID: decision.HUMANOIDS,
    INDUSTRIAL: decision.INDUSTRIAL,
    FULL: decision.OPERATIONS,
}


@dataclass(frozen=True)
class Query:
    """How to answer one question from simulation runs.

    `needs` is the series used. The trend line has no `full` results, and only it
    models industrial installations, which the other two copy. If `direct` is
    false, the model gives a related quantity: the question also depends on
    someone publishing it, so the figure is context and is never logged.
    """

    needs: str
    test: Callable[[Any], np.ndarray]
    direct: bool = True
    note: str = ""
    output: str = ""  # as in decision.py, if it differs from the usual one for `needs`


def _above(year: int, level: float) -> Callable[[baseline.Paths], np.ndarray]:
    """Runs above a level in thousands. Ties do not matter."""
    return lambda paths: paths[year] > level


def _any_fall(paths: baseline.Paths) -> np.ndarray:
    levels = np.array([paths[year] for year in range(2026, 2031)])
    return (np.diff(levels, axis=0) < 0).any(axis=0)


def _year(year: int) -> int:
    return causal.YEARS.index(year)


def _mtbi(year: int, hours: float) -> Callable[[causal.Result], np.ndarray]:
    return lambda r: r.mtbi[:, _year(year), 0, 0] >= hours


def _cheaper_than_labour(year: int, regions: tuple[str, ...]):
    def test(r: causal.Result) -> np.ndarray:
        found = np.zeros(len(r.cost), bool)
        for name in regions:
            growth = (1 + np.asarray(r.inputs[f"wage_growth.{name}"])) ** _year(year)
            wage = np.asarray(r.inputs[f"wage.{name}"]) * growth
            cost = r.cost[:, _year(year), causal.REGIONS.index(name), 0, 0]
            found |= cost < wage
        return found

    return test


def _payback(year: int, months: float) -> Callable[[causal.Result], np.ndarray]:
    return lambda r: (r.payback[:, _year(year), 1:, 0, 0] <= months).any(axis=1)


def _paid_hours(year: int, millions: float) -> Callable[[causal.Result], np.ndarray]:
    mobile = len(causal.MOBILE)
    return lambda r: (
        r.paid_hours[:, _year(year), :, :mobile].sum(axis=(1, 2)) >= millions
    )


def _component_limit(year: int) -> Callable[[causal.Result], np.ndarray]:
    parts = [causal.LIMITS.index(c) for c in causal.COMPONENTS]
    return lambda r: np.isin(r.binding_world[:, 1 : _year(year) + 1], parts).any(axis=1)


QUERIES: dict[str, Query] = {
    "F01": Query(HUMANOID, _above(2026, 50)),
    "F02": Query(HUMANOID, _above(2026, 60)),
    "F03": Query(INDUSTRIAL, _above(2026, 603.307)),
    "F04": Query(INDUSTRIAL, _above(2026, 655)),
    "F11": Query(HUMANOID, _above(2027, 100)),
    "F12": Query(HUMANOID, _any_fall),
    "F13": Query(HUMANOID, _above(2030, 250)),
    "F14": Query(HUMANOID, _above(2030, 890)),
    "F19": Query(INDUSTRIAL, _above(2029, 806)),
    "F51": Query(FULL, _mtbi(2030, 20), False, "MTBI of 20 hours or more in 2030"),
    "F52": Query(FULL, _mtbi(2034, 156), False, "MTBI of 156 hours or more in 2034"),
    "F53": Query(
        FULL,
        _cheaper_than_labour(2029, ("us", "europe")),
        False,
        "Tote handling costs less than labour in the US or Europe in 2029",
    ),
    "F54": Query(
        FULL,
        _cheaper_than_labour(2034, ("china",)),
        False,
        "Tote handling costs less than labour in China in 2034",
    ),
    "F55": Query(
        FULL,
        _payback(2029, 24),
        False,
        "Tote handling pays back in 24 months in the US or Europe in 2029",
    ),
    "F56": Query(
        FULL, _paid_hours(2030, 10), False, "All mobile robots work 10m hours in 2030"
    ),
    "F57": Query(
        FULL, _paid_hours(2034, 100), False, "All mobile robots work 100m hours in 2034"
    ),
    "F58": Query(HUMANOID, _above(2034, 1000)),
    "F59": Query(INDUSTRIAL, _above(2034, 900)),
    "F60": Query(
        FULL, _component_limit(2029), False, "A component limits output by 2029"
    ),
    "F62": Query(
        FULL,
        lambda r: r.production_cost[:, _year(2030), 0] < 20_000,
        False,
        "Production cost below $20,000 in 2030",
        output=decision.ROBOT_COST,
    ),
    "F63": Query(
        FULL,
        lambda r: r.supervision[:, _year(2031), 0, 0] < 5,
        False,
        "Supervision under 5 minutes an hour in 2031",
    ),
}


def simulate(register: dict[str, Any], samples: int | None = None) -> dict[str, Any]:
    """Runs of every model. `samples` applies to the two causal ones."""
    return {
        "baseline": baseline.run(register),
        "supply": calibration.widen(
            causal.simulate(register, causal.SUPPLY_ONLY, samples)
        ),
        "causal": causal.simulate(register, n=samples),
    }


def models_for(query: Query, year_2026: bool = False) -> tuple[str, ...]:
    """Models with their own answer. Every model takes 2026 shipments as given."""
    if query.needs == INDUSTRIAL or year_2026:
        return ("baseline",)
    return tuple(MODELS) if query.needs == HUMANOID else ("supply", "causal")


def default_model(query: Query, year_2026: bool = False) -> str:
    """The model that the decision record chooses for this question."""
    models = models_for(query, year_2026)
    chosen = SUFFIXES[decision.DEFAULT[query.output or OUTPUTS[query.needs]]]
    # Where one row stands for every model, that row is the default.
    return chosen if chosen in models else models[0]


# The three models share one 2026 distribution, so only one row is logged.
SAME_2026 = {"F01", "F02"}


def probability(query: Query, model: str, runs: Any) -> float:
    """Share of runs that answer yes."""
    if model == "baseline":
        data = runs[query.needs]
    elif query.needs == HUMANOID:
        data = {y: runs.humanoid_shipments[:, i] for i, y in enumerate(causal.YEARS)}
    else:
        data = runs
    return float(np.mean(query.test(data)))


def answers(register: dict[str, Any], samples: int | None = None) -> list[dict]:
    """One row for each question and model."""
    runs = simulate(register, samples)
    rows = []
    for key, query in QUERIES.items():
        default = default_model(query, key in SAME_2026)
        for model in models_for(query, key in SAME_2026):
            share = probability(query, model, runs[model])
            rows.append(
                {
                    "id": key,
                    "model": model,
                    "share": share,
                    "probability": min(max(round(share, 2), FLOOR), 1 - FLOOR),
                    "default": model == default,
                    "direct": query.direct,
                    "note": query.note,
                }
            )
    return rows


def version(root: Path | str = ".") -> str:
    """The last commit that changed the models or their inputs."""

    def git(*args: str) -> str:
        done = subprocess.run(
            ["git", "-C", str(root), *args, "--", *MODEL_FILES],
            capture_output=True,
            text=True,
        )
        if done.returncode:
            raise ValueError("the model version needs a git repository")
        return done.stdout.strip()

    if git("status", "--porcelain"):
        raise ValueError("commit the models and assumptions before logging forecasts")
    commit = git("log", "-1", "--abbrev=7", "--format=%h")
    if not commit:
        raise ValueError("the models are not in this repository's history")
    return commit
