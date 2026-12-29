"""Pooled estimate of `MTBI` from published hours and interventions.

This runs outside the simulator, which never reads its output. A person decides
whether to carry a result into assumptions.yaml.

The model, for site i in year t:

    log MTBI_i = level + growth * (t - 2026) + bias * (vendor-reported) + site_i
    site_i ~ Normal(0, spread)
    interventions_i ~ Poisson(hours_i / MTBI_i)

`level` is log `mtbi_2026` and `growth` is log `mtbi_annual_growth`. With a handful
of sites, weighting draws from the prior by their likelihood is exact enough and
needs only numpy.

Rule, set before the first fit: replace the current range only if the median for
2026 moves by less than a factor of two when the centre of the prior moves 16-fold,
and also when vendors' own reports are left out.
"""

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np

from . import causal
from .assumptions import validate_dataset
from .fitting import effective

DATA = "interventions.csv"
SETTLED = 2.0  # largest movement in the median that counts as settled by the data
DRAWS = 200_000
NODES, NODE_WEIGHTS = np.polynomial.hermite_e.hermegauss(40)
Row = dict[str, Any]


@dataclass(frozen=True)
class Prior:
    """Priors on the log scale. `bias` and `spread` are half-normal scales."""

    centre: float = 2.0  # hours, the median of the current range
    level_sd: float = 2.0  # 10% to 90% spans a factor of 170
    bias: float = 1.0  # vendors may overstate by a factor of 7 at the 95th percentile
    spread: float = 1.0


@dataclass(frozen=True)
class Case:
    label: str
    prior: Prior = Prior()
    vendors: bool = True
    inspection: bool = False


WIDE = Prior()
MAIN = "Wide prior"
CASES = (
    Case(MAIN),
    Case("Wide prior centred on 0.5 hours", replace(WIDE, centre=0.5)),
    Case("Wide prior centred on 8 hours", replace(WIDE, centre=8.0)),
    Case("No allowance for vendor bias", replace(WIDE, bias=0.0)),
    Case("Strong vendor bias", replace(WIDE, bias=2.0)),
    Case("Sites differ more", replace(WIDE, spread=2.0)),
    Case("Without vendors' reports", vendors=False),
    Case("With inspection robots", inspection=True),
)
SETTLING = (MAIN, *(c.label for c in CASES[1:3]), "Without vendors' reports")


def load(folder: Path | str = "data") -> list[Row]:
    """The sites, with numbers in place of text."""
    rows = []
    for row in validate_dataset(Path(folder) / DATA):
        year, _, month = row["period"].partition("-")
        rows.append(
            {
                **row,
                "hours": float(row["hours"]),
                "interventions": float(row["interventions"]),
                # Middle of the month, or of the year if no month is given.
                "years": int(year) - 2026 + ((int(month) - 0.5) / 12 - 0.5)
                if month
                else int(year) - 2026,
            }
        )
    return rows


def chosen(rows: list[Row], case: Case) -> list[Row]:
    return [
        row
        for row in rows
        if (case.vendors or row["measured_by"] != "vendor")
        and (case.inspection or row["use"] == "main")
    ]


def log_likelihood(row: Row, log_mtbi: np.ndarray, spread: np.ndarray) -> np.ndarray:
    """Chance of the count at one site, averaged over how sites differ."""
    site = log_mtbi[:, None] + spread[:, None] * NODES
    log_rate = np.log(row["hours"]) - site
    each = row["interventions"] * log_rate - np.exp(np.minimum(log_rate, 700))
    top = each.max(axis=1, keepdims=True)
    mean = np.exp(each - top) @ (NODE_WEIGHTS / NODE_WEIGHTS.sum())
    return top[:, 0] + np.log(mean)


def _quantiles(x: np.ndarray, weight: np.ndarray) -> list[float]:
    order = np.argsort(x)
    total = np.cumsum(weight[order])
    last = len(x) - 1
    return [
        float(x[order][min(np.searchsorted(total, q * total[-1]), last)])
        for q in (0.1, 0.5, 0.9)
    ]


def fit(register: dict[str, Any], rows: list[Row], case: Case, n: int = DRAWS) -> Row:
    """Ranges for the two inputs before and after seeing the chosen sites."""
    prior, seed = case.prior, register["seed"]
    rng = np.random.default_rng([seed, 56])
    level = rng.normal(np.log(prior.centre), prior.level_sd, n)
    bias = np.abs(rng.normal(0, 1, n)) * prior.bias
    spread = np.abs(rng.normal(0, 1, n)) * prior.spread
    # Growth keeps the range in assumptions.yaml. Few sites repeat a measurement.
    growth = np.broadcast_to(
        np.asarray(causal.draw(register, n)["mtbi_annual_growth"], float), (n,)
    )
    used = chosen(rows, case)
    total = np.zeros(n)
    for row in used:
        vendor = row["measured_by"] == "vendor"
        log_mtbi = level + np.log(growth) * row["years"] + bias * vendor
        total += log_likelihood(row, log_mtbi, spread)
    weight = np.exp(total - total.max())
    even = np.ones(n)
    return {
        "case": case.label,
        "sites": len(used),
        "mtbi_2026_before": _quantiles(np.exp(level), even),
        "mtbi_2026": _quantiles(np.exp(level), weight),
        "growth_before": _quantiles(growth, even),
        "growth": _quantiles(growth, weight),
        "effective": effective(weight),
    }


def fit_all(register: dict[str, Any], rows: list[Row], n: int = DRAWS) -> list[Row]:
    return [fit(register, rows, case, n) for case in CASES]


def movement(results: list[Row]) -> float:
    """Largest ratio between the medians that the rule compares."""
    medians = [r["mtbi_2026"][1] for r in results if r["case"] in SETTLING]
    return max(medians) / min(medians)


def settled(results: list[Row]) -> bool:
    return movement(results) < SETTLED
