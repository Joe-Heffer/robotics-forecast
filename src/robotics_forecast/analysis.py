"""Summaries, comparisons, sensitivity and a history check for the causal model."""

from dataclasses import dataclass
from typing import Any

import numpy as np

from . import causal
from .assumptions import sample_distribution, values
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


KEY_YEARS = (2027, 2030, 2035)
MEASURES = ("shipments", "paid_hours", "us_cost", "mtbi")
BINS = 20  # equal groups of runs used to measure an input's share of variance


def outcomes(result: causal.Result) -> dict[str, np.ndarray]:
    """The results used to rank inputs: four measures in three years."""
    us = REGIONS.index("us")
    hours = result.paid_hours[..., : len(MOBILE)].sum(axis=(2, 3))
    measures = {
        "shipments": result.humanoid_shipments,
        "paid_hours": hours,
        "us_cost": result.cost[:, :, us, 0, 0],
        "mtbi": result.mtbi[:, :, 0, 0],
    }
    return {
        f"{name}_{year}": sample[:, YEARS.index(year)]
        for name, sample in measures.items()
        for year in KEY_YEARS
    }


def _ranks(x: np.ndarray) -> np.ndarray:
    ranks = np.empty(len(x))
    ranks[np.argsort(x, kind="stable")] = np.arange(len(x))
    return ranks


def _group(x: np.ndarray) -> np.ndarray:
    """Group runs by value if there are few values, or into equal bins."""
    found, index = np.unique(x, return_inverse=True)
    if len(found) <= BINS:
        return index
    return (_ranks(x) * BINS / len(x)).astype(int)


def variance_share(groups: np.ndarray, ranks: np.ndarray) -> float:
    """Share of the variance in an outcome's rank that one input accounts for.

    This is a first-order Sobol index on ranks: the average fall in variance if the
    input were known. Grouping alone gives a small positive value by chance, which
    is taken off.
    """
    size = np.bincount(groups)
    means = np.bincount(groups, weights=ranks) / size
    between = float(size @ (means - ranks.mean()) ** 2)
    within = float(ranks.var() * len(ranks)) - between
    noise = (len(size) - 1) * within / (len(ranks) - len(size))
    return max(0.0, (between - noise) / (between + within))


# Draws that are not in the causal section, and the register entry behind each.
OTHER_DRAWS = {
    "shipments_2026": ("humanoid", "shipped_q4_2026"),
    "slump_year": ("humanoid", "slump"),
    "section_232_year": ("causal", "section_232"),
}


def _uncertain(register: dict[str, Any], result: causal.Result):
    """Name, status and draws of every uncertain input.

    Yearly noise has a column for each year, which holds the total so far.
    """
    noise = result.inputs["noise"].copy()
    noise[:, 0] = 0  # 2026 is observed
    if register["causal"]["annual_log_sd"]["value"]:
        status = register["causal"]["annual_log_sd"]["status"]
        yield "annual_log_sd", status, np.cumsum(noise, axis=1)
    for name, value in result.inputs.items():
        if not isinstance(value, np.ndarray) or value.ndim != 1:
            continue
        section, root = OTHER_DRAWS.get(name, ("causal", name.split(".")[0]))
        if root not in register[section]:
            continue
        label = f"{section}.{root}" if name in OTHER_DRAWS else name
        yield label, register[section][root]["status"], value


def sensitivity(register: dict[str, Any], result: causal.Result) -> list[Row]:
    """Rank correlation and variance share of each uncertain input."""
    ranked = {k: _ranks(v) for k, v in outcomes(result).items()}
    rows = []
    for name, status, value in _uncertain(register, result):
        if np.ptp(value) == 0:
            continue
        columns = value.reshape(len(value), -1).T
        prepared = [(_ranks(x), _group(x)) for x in columns]
        row: Row = {"input": name, "status": status}
        for key, outcome in ranked.items():
            year = int(key.rsplit("_", 1)[1])
            index = YEARS.index(year) if len(prepared) > 1 else 0
            ranks, groups = prepared[index]
            row[key] = float(np.corrcoef(ranks, outcome)[0, 1])
            row[f"share_{key}"] = variance_share(groups, outcome)
        row["largest"] = max(abs(row[k]) for k in ranked)
        rows.append(row)
    return sorted(rows, key=lambda row: -row["largest"])


def leading(rows: list[Row], year: int, top: int = 10, by: str = "mean") -> list[Row]:
    """The guesses and estimates behind most variance in one year.

    `by` is one measure, or the average of all four.
    """
    keys = [k for k in rows[0] if k.startswith("share_") and k.endswith(str(year))]
    out = []
    for row in rows:
        if row["status"] == "measured":
            continue
        kept = {k.removeprefix("share_").removesuffix(f"_{year}"): row[k] for k in keys}
        mean = sum(kept.values()) / len(kept)
        out.append(
            {"input": row["input"], "status": row["status"], "mean": mean, **kept}
        )
    return sorted(out, key=lambda row: -row[by])[:top]


def unexplained(rows: list[Row], year: int) -> dict[str, float]:
    """Variance left over: interactions between inputs, and yearly noise."""
    keys = [k for k in rows[0] if k.startswith("share_") and k.endswith(str(year))]
    return {
        k.removeprefix("share_").removesuffix(f"_{year}"): 1 - sum(r[k] for r in rows)
        for k in keys
    }


def _scaled(spec: Any, factor: float) -> Any:
    if isinstance(spec, dict):
        return {k: _scaled(v, factor) for k, v in spec.items()}
    # A figure below 1 may be a share, so it stops there.
    return min(spec * factor, 1.0) if spec < 1 else spec * factor


def _fixed(spec: Any) -> bool:
    if isinstance(spec, dict):
        if "type" in spec or causal.is_distribution(spec):
            return False
        return all(_fixed(v) for v in spec.values())
    return isinstance(spec, int | float)


# A 10% change has no meaning for a switch, a set of dates or a set of shares.
NOT_SCALED = {"section_232", "import_ban", "assembly_split", "certification_year"}


def fixed_inputs(register: dict[str, Any], n: int = 2000) -> list[Row]:
    """Effect of moving each fixed causal guess or estimate 10% up and down.

    A fixed input has no variance, so the ranking above cannot show it. All entries
    of a mapped input move together. Effects are ratios of medians, high to low.
    """
    rows = []
    for name, entry in register["causal"].items():
        spec = entry.get("value")
        skip = entry["status"] == "measured" or name in NOT_SCALED
        if skip or spec is None or not _fixed(spec):
            continue
        ends = [
            outcomes(causal.simulate(register, n=n, overrides={name: _scaled(spec, x)}))
            for x in (0.9, 1.1)
        ]
        row: Row = {"input": name, "status": entry["status"]}
        for key in ends[0]:
            low, high = (float(np.median(end[key])) for end in ends)
            row[key] = high / low - 1
        row["largest"] = max(abs(row[k]) for k in ends[0])
        rows.append(row)
    return sorted(rows, key=lambda row: -row["largest"])


def trend_variance(register: dict[str, Any], year: int) -> list[Row]:
    """What drives the trend line, as shares of the variance of log shipments."""
    a = values(register, "humanoid")
    ahead = year - YEARS[0]
    rng = np.random.default_rng([register["seed"], 2])
    q4 = sample_distribution({"type": "triangular", **a["shipped_q4_2026"]}, rng, 50000)
    slump = a["slump"]
    years = slump["last_year"] - slump["first_year"] + 1
    passed = min(max(year - slump["first_year"] + 1, 0), years)
    chance = slump["probability"] * passed / years
    parts = {
        "persistent_log_sd": (ahead * a["persistent_log_sd"]) ** 2,
        "annual_log_sd": ahead * a["annual_log_sd"] ** 2,
        "slump": chance * (1 - chance) * slump["log_drop"] ** 2,
        "shipped_q4_2026": float(np.log(a["shipped_jan_sep_2026"] + q4).var()),
    }
    total = sum(parts.values())
    rows = [
        {
            "input": f"humanoid.{name}",
            "status": register["humanoid"][name]["status"],
            "share": part / total,
        }
        for name, part in parts.items()
    ]
    return sorted(rows, key=lambda row: -row["share"])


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
