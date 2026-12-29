"""Summaries, comparisons, sensitivity and a history check for the causal model."""

from dataclasses import dataclass
from typing import Any

import numpy as np

from . import causal
from .causal import COMPONENTS, LIMITS, MOBILE, REGIONS, TASKS, TYPES, YEARS, Loops

MATERIAL_DISTANCE = 0.1  # smallest Kolmogorov-Smirnov distance that counts
PARITY_MONTHS = 24  # payback at which a task counts as having reached parity
QUANTILES = (0.1, 0.5, 0.9)
Row = dict[str, Any]


def quantiles(sample: np.ndarray, at=QUANTILES) -> np.ndarray:
    """Nearest-rank quantiles over runs, which stay valid when some are infinite."""
    ordered = np.sort(sample, axis=0)
    last = len(sample) - 1
    return ordered[[round(q * last) for q in at]]


def _rows(metric, unit, sample, axes) -> list[Row]:
    """One row per year and cell. `axes` names the axes after run and year."""
    low, mid, high = quantiles(sample)
    rows = []
    for index in np.ndindex(mid.shape):
        row: Row = {"metric": metric, "year": YEARS[index[0]], "unit": unit}
        for (name, labels), i in zip(axes, index[1:], strict=True):
            row[name] = labels[i]
        for key, x in (("p10", low), ("p50", mid), ("p90", high)):
            value = float(x[index])
            row[key] = value if np.isfinite(value) else None
        rows.append(row)
    return rows


def component_ceiling(result: causal.Result) -> np.ndarray:
    """Humanoids a year that the scarcest component would allow, if none went
    to mobile manipulators."""
    use = np.array(
        [result.inputs[f"component_intensity.humanoid.{c}"] for c in COMPONENTS]
    )
    used = use > 0
    return (result.component_ceiling[:, :, used] / use[used]).min(axis=2)


def binding_shares(binding: np.ndarray) -> np.ndarray:
    """Share of runs in which each limit binds, with the limits on the last axis."""
    return np.stack([(binding == i).mean(axis=0) for i in range(len(LIMITS))], axis=-1)


def parity(result: causal.Result) -> list[Row]:
    """When each robot type first pays back on each task, earliest first.

    `year` is the first year by which at least half of runs have reached parity,
    or None. Runs count from their first year, even if payback later lengthens.
    """
    reached = np.logical_or.accumulate(result.payback <= PARITY_MONTHS, axis=1)
    shares = reached.mean(axis=0)
    rows = []
    for r, t, k in np.ndindex(shares.shape[1:]):
        path = shares[:, r, t, k]
        half = np.flatnonzero(path >= 0.5)
        rows.append(
            {
                "region": REGIONS[r],
                "type": TYPES[t],
                "task": TASKS[k],
                "year": YEARS[half[0]] if len(half) else None,
                "shares": {year: float(x) for year, x in zip(YEARS, path, strict=True)},
            }
        )
    return sorted(
        rows, key=lambda row: (row["year"] or 9999, -sum(row["shares"].values()))
    )


def summary(result: causal.Result) -> list[Row]:
    """Every output as tidy rows. An empty quantile means it never pays back."""
    region, kind, task = ("region", REGIONS), ("type", TYPES), ("task", TASKS)
    r = result
    rows = [
        *_rows("humanoid_shipments", "thousand robots", r.humanoid_shipments, []),
        *_rows(
            "industrial_installations_copied_from_baseline",
            "thousand robots",
            r.industrial_installations,
            [],
        ),
        *_rows("v1_deliveries", "thousand robots", r.v1_units, [region, kind]),
        *_rows("v1_demand", "thousand robots", r.v1_demand, [region, kind]),
        *_rows("task_share", "share of work", r.task_share, [region, kind, task]),
        *_rows("paid_autonomous_hours", "million hours", r.paid_hours, [region, kind]),
        *_rows("mtbi", "operating hours", r.mtbi, [kind, task]),
        *_rows("h95", "operating hours", r.mtbi * causal.H95_FACTOR, [kind, task]),
        *_rows("interventions", "per operating hour", 1 / r.mtbi, [kind, task]),
        *_rows(
            "supervision_ratio",
            "minutes per operating hour",
            r.supervision,
            [kind, task],
        ),
        *_rows("cost_per_useful_hour", "US$", r.cost, [region, kind, task]),
        *_rows("payback", "months", r.payback, [region, kind, task]),
        *_rows("production_cost", "US$", r.production_cost, [("type", MOBILE)]),
        *_rows("component_ceiling", "thousand humanoids", component_ceiling(r), []),
        *_rows("funding", "index, 2026 = 1", r.funding, []),
    ]
    rows += [
        {
            "metric": "parity",
            "year": year,
            "unit": "share of runs",
            "region": row["region"],
            "type": row["type"],
            "task": row["task"],
            "share": share,
        }
        for row in parity(r)
        for year, share in row["shares"].items()
    ]
    places = [("world", r.binding_world)]
    places += [(name, r.binding[:, :, i]) for i, name in enumerate(REGIONS)]
    for place, binding in places:
        shares = binding_shares(binding)
        for y, year in enumerate(YEARS):
            for i, limit in enumerate(LIMITS):
                rows.append(
                    {
                        "metric": "binding_limit",
                        "year": year,
                        "unit": "share of runs",
                        "region": place,
                        "limit": limit,
                        "share": float(shares[y, i]),
                    }
                )
    return rows


def distance(a: np.ndarray, b: np.ndarray) -> float:
    """Kolmogorov-Smirnov distance: 0 for the same distribution, 1 for no overlap."""
    a, b = np.sort(a), np.sort(b)
    points = np.concatenate([a, b])
    below = [np.searchsorted(x, points, side="right") / len(x) for x in (a, b)]
    return float(np.abs(below[0] - below[1]).max())


def _mobile(result: causal.Result) -> np.ndarray:
    return result.v1_units[..., : len(MOBILE)].sum(axis=3)


def compare(register: dict[str, Any], n: int | None = None) -> list[Row]:
    """Change one part of the model at a time, using the same random draws."""
    cases: list[tuple[str, Loops, str | None]] = [
        ("default", Loops(), None),
        ("no data loop", Loops(data=False), None),
        ("no cost loop", Loops(cost=False), None),
        ("no slump", Loops(capital="off"), None),
        ("capital loop", Loops(capital="loop"), None),
        ("no supply limits", Loops(supply_limits=False), None),
        ("supply only", causal.SUPPLY_ONLY, None),
    ]
    cases += [(name, Loops(), name) for name in register["policy_regimes"]]
    rows, base = [], None
    for label, loops, policy in cases:
        r = causal.simulate(
            register, loops, n, overrides=causal.regime(register, policy)
        )
        kept = {
            "ships": r.humanoid_shipments,
            "regions": _mobile(r).sum(axis=1),
            "hours": r.paid_hours[..., : len(MOBILE)].sum(axis=(2, 3)),
        }
        base = base or kept
        mobile = _mobile(r)
        medians = np.median(mobile, axis=0)
        total = mobile.sum(axis=1)
        row: Row = {
            "case": label,
            "shipments_2030": float(np.median(kept["ships"][:, 4])),
            "shipments_2035": float(np.median(kept["ships"][:, -1])),
            "paid_hours_2035": float(np.median(kept["hours"][:, -1])),
            "distance_shipments": max(
                distance(kept["ships"][:, y], base["ships"][:, y]) for y in (4, -1)
            ),
            "distance_hours": max(
                distance(kept["hours"][:, y], base["hours"][:, y]) for y in (4, -1)
            ),
            "distance_regions": max(
                distance(kept["regions"][:, i], base["regions"][:, i])
                for i in range(len(REGIONS))
            ),
            "china_share": float(np.median(total[:, 0] / total.sum(axis=1))),
        }
        for i, name in enumerate(REGIONS):
            row[f"{name}_units"] = float(np.median(total[:, i]))
            passed = np.flatnonzero(medians[:, i] >= 10)
            row[f"{name}_10k_year"] = YEARS[passed[0]] if len(passed) else None
        rows.append(row)
    return rows


def outcomes(result: causal.Result) -> dict[str, np.ndarray]:
    """The results used to rank inputs."""
    us = REGIONS.index("us")
    return {
        "shipments_2030": result.humanoid_shipments[:, 4],
        "shipments_2035": result.humanoid_shipments[:, -1],
        "paid_hours_2035": result.paid_hours[:, -1, :, : len(MOBILE)].sum(axis=(1, 2)),
        "us_cost_2035": result.cost[:, -1, us, 0, 0],
        "mtbi_2035": result.mtbi[:, -1, 0, 0],
    }


def _ranks(x: np.ndarray) -> np.ndarray:
    ranks = np.empty(len(x))
    ranks[np.argsort(x, kind="stable")] = np.arange(len(x))
    return ranks


def sensitivity(register: dict[str, Any], result: causal.Result) -> list[Row]:
    """Rank correlation of each uncertain input with each outcome."""
    ranked = {k: _ranks(v) for k, v in outcomes(result).items()}
    rows = []
    for name, value in result.inputs.items():
        root = name.split(".")[0]
        if root not in register["causal"] or not isinstance(value, np.ndarray):
            continue
        ranks = _ranks(value)
        row: Row = {"input": name, "status": register["causal"][root]["status"]}
        for key, outcome in ranked.items():
            row[key] = float(np.corrcoef(ranks, outcome)[0, 1])
        row["largest"] = max(abs(row[k]) for k in ranked)
        rows.append(row)
    return sorted(rows, key=lambda row: -row["largest"])


@dataclass
class Fit:
    result: causal.Result
    index: np.ndarray
    effective_runs: float
    narrowed: list[Row]


def fit(register: dict[str, Any], prior: causal.Result, log_sd: float = 0.5) -> Fit:
    """Down-weight runs that contradict 2026.

    The check is one-sided. Payback alone cannot have called for more humanoids in
    2026 than were delivered for paid V1 work. Falling short is no contradiction,
    because pilots are bought for other reasons. `log_sd` allows for source error.
    """
    p = prior.inputs
    three = sum(p[f"v1_region_split.{r}"] for r in REGIONS)
    paid = p["shipments_2026"] * p["v1_share_of_shipments"] * three
    paid = paid * p["paid_share_2026"]
    excess = np.log(np.maximum(prior.economic_demand_2026 / paid, 1))
    weight = np.exp(-0.5 * (excess / log_sd) ** 2)
    weight /= weight.sum()
    n = len(weight)
    # Systematic resampling adds less noise than independent draws.
    rng = np.random.default_rng([register["seed"], 1])
    points = (rng.random() + np.arange(n)) / n
    index = np.minimum(np.searchsorted(np.cumsum(weight), points), n - 1)
    result = causal.simulate(register, prior.loops, inputs=causal.resample(p, index))
    narrowed = []
    for name, value in p.items():
        if name.split(".")[0] not in register["causal"]:
            continue
        if not isinstance(value, np.ndarray):
            continue
        before, after = quantiles(value), quantiles(value[index])
        narrowed.append(
            {
                "input": name,
                "before": before.tolist(),
                "after": after.tolist(),
                "width": float((after[2] - after[0]) / (before[2] - before[0])),
                "distance": distance(value, value[index]),
            }
        )
    narrowed.sort(key=lambda row: -row["distance"])
    return Fit(result, index, float(1 / (weight**2).sum()), narrowed)
