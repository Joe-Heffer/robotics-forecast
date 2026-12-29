"""Rival models: backtests on past series, the decision rule and forward runs.

The rule in docs/decision-rule.md was fixed before any of this was run.
"""

import copy
import math
from collections import defaultdict
from typing import Any
from zlib import crc32

import numpy as np

from . import analysis, baseline, causal
from .assumptions import values
from .causal import Loops
from .history import Series
from .scoring import coverage, crps, pinball

HORIZONS = (1, 3, 5, 8)
MIN_HISTORY = 5  # consecutive yearly figures needed before a cutoff
WINDOW = 10  # yearly changes used to fit a trend
SMOOTHING = 0.5
MIN_SD = 0.01  # stops a flat stretch of history from implying certainty
DRAWS = 2000

NO_CHANGE, SMOOTHED, TREND = "no change", "smoothing", "trend line"
SUPPLY, FITTED = "cost and supply", "Wright's law, fitted"
FULL, FULL_CAPITAL = "full causal", "full causal, capital loop"
RUNGS = {NO_CHANGE: 0, SMOOTHED: 0, TREND: 1, SUPPLY: 2, FITTED: 2, FULL: 3}
# The fitted version is shown for information and does not enter the decision.
LADDER = (NO_CHANGE, SMOOTHED, TREND, SUPPLY)

MIN_GAIN = 0.10
MIN_DOMAINS = 2
MIN_WINDOWS = 4

COVERS = {
    NO_CHANGE: "whole model",
    SMOOTHED: "whole model",
    TREND: "form of the model, with growth fitted to the past in place of judgement",
    SUPPLY: "learning curve and limit on capacity growth, using the ranges in "
    "assumptions.yaml. Demand comes from the trend line. Payback, competition, "
    "adoption and policy are not tested",
    FULL: "nothing. No past series has interventions, supervision or robot data, and "
    "the only yearly humanoid figures are 2025 and part of 2026",
}
Row = dict[str, Any]


# --- Models fitted to a history. Each returns draws with axes (run, year ahead). ---


def _recent(history: np.ndarray) -> np.ndarray:
    return np.diff(np.log(history))[-WINDOW:]


def no_change(history, ahead, rng, n):
    changes = _recent(history)
    sd = max(MIN_SD, math.sqrt(np.mean(changes**2)))
    walk = np.cumsum(rng.normal(0, sd, (n, ahead)), axis=1)
    return history[-1] * np.exp(walk)


def smoothing(history, ahead, rng, n):
    """Simple exponential smoothing of the logarithm, which forecasts a flat line."""
    logs = np.log(history)
    level, errors = logs[0], []
    for x in logs[1:]:
        errors.append(x - level)
        level += SMOOTHING * errors[-1]
    sd = max(MIN_SD, math.sqrt(np.mean(np.square(errors[-WINDOW:]))))
    spread = sd * np.sqrt(1 + np.arange(ahead) * SMOOTHING**2)
    return np.exp(level + rng.normal(0, 1, (n, ahead)) * spread)


def trend(history, ahead, rng, n):
    """The baseline's form: median growth, a lasting error and yearly shocks."""
    changes = _recent(history)
    sd = max(MIN_SD, changes.std(ddof=1))
    lasting = rng.normal(0, sd / math.sqrt(len(changes)), (n, 1))
    growth = changes.mean() + lasting + rng.normal(0, sd, (n, ahead))
    return history[-1] * np.exp(np.cumsum(growth, axis=1))


def supply_limited(history, ahead, rng, n, inputs, stock):
    """Trend demand, held back by capacity that can only grow so fast.

    For a stock, capacity limits the yearly addition. A stock may still shrink.
    """
    demand = trend(history, ahead, rng, n)
    last = history[-1]
    output = max(history[-1] - history[-2], 0) if stock else last
    if output == 0:
        return demand  # nothing was added last year, so capacity is unknown
    capacity = np.full(n, output * inputs["capacity_headroom"])
    level = np.full(n, last)
    out = np.empty_like(demand)
    for t in range(ahead):
        limit = level + capacity if stock else capacity
        level = np.minimum(demand[:, t], limit)
        out[:, t] = level
        capacity = capacity * (1 + inputs["component_growth_limit"])
    return out


def wright(cost, volume, volume_ahead, inputs):
    """The causal model's cost equation, driven by cumulative volume."""
    floor = inputs["cost_floor_share"][:, None]
    exponent = np.log2(1 - inputs["learning_rate"])[:, None]
    ratio = np.maximum(volume_ahead / volume[-1], 1)
    return cost[-1] * (floor + (1 - floor) * ratio**exponent)


def learning_slope(cost, volume) -> tuple[float, float, float]:
    """Slope of log cost on log cumulative volume, its error and the yearly noise."""
    x, y = np.diff(np.log(volume)), np.diff(np.log(cost))
    slope = float(x @ y / (x @ x))
    noise = math.sqrt(np.sum((y - slope * x) ** 2) / (len(x) - 1))
    return slope, noise / math.sqrt(x @ x), noise


def wright_fitted(cost, volume, volume_ahead, rng):
    slope, error, noise = learning_slope(cost, volume)
    n, ahead = volume_ahead.shape
    slopes = rng.normal(slope, error, (n, 1))
    shocks = np.cumsum(rng.normal(0, max(MIN_SD, noise), (n, ahead)), axis=1)
    return cost[-1] * np.exp(slopes * np.log(volume_ahead / volume[-1]) + shocks)


# --- Rolling cutoffs ---


def _run_up(known: dict[int, float], cutoff: int) -> np.ndarray:
    """Figures for the unbroken run of years that ends at the cutoff."""
    years = [cutoff]
    while years[-1] - 1 in known:
        years.append(years[-1] - 1)
    return np.array([known[y] for y in reversed(years) if y in known])


def _supply_inputs(register: dict[str, Any], n: int) -> dict[str, Any]:
    drawn = causal.draw(register, n)
    names = "capacity_headroom", "component_growth_limit"
    names += "learning_rate", "cost_floor_share"
    # A fixed value still needs one entry for each run.
    return {k: np.broadcast_to(np.asarray(drawn[k], float), (n,)) for k in names}


def forecasts_at(
    series: dict[tuple[str, str], Series],
    key: tuple[str, str],
    cutoff: int,
    inputs: dict[str, Any],
    seed: int,
    ahead: int = max(HORIZONS),
) -> tuple[dict[str, np.ndarray], bool]:
    """Every model that can run on a series, using only figures to the cutoff."""
    one, n = series[key], len(inputs["learning_rate"])
    known, revised = one.known(cutoff)
    past = _run_up(known, cutoff)
    if len(past) < MIN_HISTORY:
        return {}, revised

    def stream(name):
        return np.random.default_rng([seed, cutoff, crc32("/".join(name).encode())])

    out = {
        NO_CHANGE: no_change(past, ahead, stream(key), n),
        SMOOTHED: smoothing(past, ahead, stream(key), n),
        TREND: trend(past, ahead, stream(key), n),
    }
    kind = one.kind
    if kind.output == "volume":
        # The same stream as the trend line, so they differ only by the limit.
        out[SUPPLY] = supply_limited(past, ahead, stream(key), n, inputs, kind.stock)
    elif kind.volume:
        driver = key[0], kind.volume
        known, late = series[driver].known(cutoff)
        volume = _run_up(known, cutoff)
        size = min(len(volume), len(past))
        if size >= MIN_HISTORY:
            revised |= late
            volume_ahead = supply_limited(
                volume, ahead, stream(driver), n, inputs, True
            )
            out[SUPPLY] = wright(past, volume, volume_ahead, inputs)
            rng = stream((*key, "fitted"))
            out[FITTED] = wright_fitted(past[-size:], volume[-size:], volume_ahead, rng)
    return out, revised


def backtest(
    register: dict[str, Any],
    series: dict[tuple[str, str], Series],
    n: int = DRAWS,
) -> list[Row]:
    """Score every model at every cutoff and horizon that has an outcome."""
    inputs = _supply_inputs(register, n)
    rows = []
    for key, one in series.items():
        if one.kind.proxy:
            continue
        actual = one.actual()
        for cutoff in sorted(actual):
            targets = [h for h in HORIZONS if cutoff + h in actual]
            if not targets:
                continue
            draws, revised = forecasts_at(series, key, cutoff, inputs, register["seed"])
            for model, sample in draws.items():
                for h in targets:
                    x, y = np.log(sample[:, h - 1]), math.log(actual[cutoff + h])
                    low, mid, high = np.quantile(x, analysis.QUANTILES)
                    rows.append(
                        {
                            "domain": one.domain,
                            "series": one.name,
                            "output": one.kind.output,
                            "model": model,
                            "cutoff": cutoff,
                            "horizon": h,
                            "revised": revised,
                            "crps": crps(x, y),
                            "pinball_10": pinball(low, y, 0.1),
                            "pinball_50": pinball(mid, y, 0.5),
                            "pinball_90": pinball(high, y, 0.9),
                            "covered": coverage(low, high, y),
                            "ape": abs(math.exp(mid - y) - 1),
                            "error": abs(mid - y),
                        }
                    )
    return rows


def windows(cutoffs, horizon: int) -> int:
    """Most forecasts that can be kept without their windows overlapping."""
    count, free_from = 0, -math.inf
    for cutoff in sorted(set(cutoffs)):
        if cutoff >= free_from:
            count, free_from = count + 1, cutoff + horizon
    return count


MEASURES = ("crps", "pinball_10", "pinball_50", "pinball_90", "covered", "ape")


def summary(rows: list[Row]) -> list[Row]:
    """Average scores by series, horizon and model, with skill over the trend line."""
    groups = defaultdict(list)
    for row in rows:
        groups[row["domain"], row["series"], row["horizon"], row["model"]].append(row)
    out = []
    for (domain, name, h, model), group in groups.items():
        cutoffs = {r["cutoff"] for r in group}
        reference = {
            r["cutoff"]: r["crps"] for r in groups.get((domain, name, h, TREND), [])
        }
        shared = [r for r in group if r["cutoff"] in reference]
        base = sum(reference[r["cutoff"]] for r in shared)
        out.append(
            {
                "domain": domain,
                "series": name,
                "output": group[0]["output"],
                "horizon": h,
                "model": model,
                "cutoffs": len(cutoffs),
                "windows": windows(cutoffs, h),
                "revised": sum(r["revised"] for r in group),
                **{m: float(np.mean([r[m] for r in group])) for m in MEASURES},
                "skill": 1 - sum(r["crps"] for r in shared) / base if base else None,
            }
        )
    return out


def head_to_head(rows, challenger, incumbent, output, horizon) -> Row:
    """Compare two models on the forecasts both made, by the decision rule."""
    scores: dict[tuple, dict[str, float]] = defaultdict(dict)
    for r in rows:
        if r["output"] == output and r["horizon"] == horizon:
            scores[r["domain"], r["series"], r["cutoff"]][r["model"]] = r["crps"]
    by_series = defaultdict(list)
    for (domain, name, cutoff), found in scores.items():
        if challenger in found and incumbent in found:
            by_series[domain, name].append(
                (cutoff, found[challenger], found[incumbent])
            )
    by_domain = defaultdict(list)
    count = 0
    for (domain, _), pairs in by_series.items():
        by_domain[domain].append(np.mean([p[1:] for p in pairs], axis=0))
        count += windows([p[0] for p in pairs], horizon)
    means = {d: np.mean(v, axis=0) for d, v in by_domain.items()}
    row: Row = {
        "output": output,
        "horizon": horizon,
        "challenger": challenger,
        "incumbent": incumbent,
        "domains": len(means),
        "windows": count,
        "gain": None,
        "domains_won": 0,
        "passes": False,
    }
    if means:
        new, old = np.mean(list(means.values()), axis=0)
        row["gain"] = float(1 - new / old)
        row["domains_won"] = sum(bool(m[0] < m[1]) for m in means.values())
        row["passes"] = bool(
            row["gain"] >= MIN_GAIN
            and row["domains_won"] > len(means) / 2
            and len(means) >= MIN_DOMAINS
            and count >= MIN_WINDOWS
        )
    return row


def decide(rows: list[Row]) -> tuple[list[Row], list[Row]]:
    """Climb the ladder. Returns the winners and every comparison made."""
    winners, contests = [], []
    for output in ("volume", "cost"):
        for h in HORIZONS:
            incumbent = LADDER[0]
            for challenger in LADDER[1:]:
                contest = head_to_head(rows, challenger, incumbent, output, h)
                contests.append(contest)
                if contest["passes"]:
                    incumbent = challenger
            winners.append({"output": output, "horizon": h, "model": incumbent})
    return winners, contests


def _weighted_quantile(groups: list[list[float]], q: float) -> float:
    """Quantile over groups of any size that count equally."""
    pairs = sorted((x, 1 / len(g) / len(groups)) for g in groups for x in g)
    below = np.cumsum([w for _, w in pairs])
    return pairs[int(np.searchsorted(below, q - 1e-9))][0]


def calibration(rows: list[Row], model: str = SUPPLY) -> list[Row]:
    """Range that would have held 80% of a model's past volume forecasts.

    `left_out` tests it: each domain is checked against a range set by the others.
    """
    out = []
    for h in HORIZONS:
        errors, covered = defaultdict(list), defaultdict(list)
        for r in rows:
            if (r["output"], r["model"], r["horizon"]) == ("volume", model, h):
                errors[r["domain"]].append(r["error"])
                covered[r["domain"]].append(r["covered"])
        if len(errors) < MIN_DOMAINS:
            continue
        held = []
        for domain, found in errors.items():
            others = [v for d, v in errors.items() if d != domain]
            held.append(np.mean(np.array(found) <= _weighted_quantile(others, 0.8)))
        out.append(
            {
                "horizon": h,
                "domains": len(errors),
                "own": float(np.mean([np.mean(v) for v in covered.values()])),
                "needed": float(_weighted_quantile(list(errors.values()), 0.8)),
                "left_out": float(np.mean(held)),
            }
        )
    return out


SURGE = 1.8  # growth in a year that counts as a surge, as a multiple


def after_surges(series: dict[tuple[str, str], Series]) -> list[Row]:
    """Growth in yearly volume the year after a surge, as a share of the surge.

    Totals and fleets are turned into yearly additions, to match shipments.
    """
    out = []
    for (domain, _), one in series.items():
        if one.kind.output != "volume":
            continue
        level = one.actual()
        flow = (
            {y: level[y] - level[y - 1] for y in level if y - 1 in level}
            if one.kind.stock
            else level
        )
        for year in sorted(flow):
            run = [flow.get(year + d, 0) for d in (-1, 0, 1)]
            if min(run) > 0 and run[1] / run[0] >= SURGE:
                surge, after = np.diff(np.log(run))
                out.append(
                    {
                        "domain": domain,
                        "year": year,
                        "surge": float(surge),
                        "after": float(after),
                        "ratio": float(after / surge),
                    }
                )
    return out


def published(forecasts: list[dict]) -> list[Row]:
    """Errors in published forecasts, beside assuming no change."""
    groups = defaultdict(list)
    for f in forecasts:
        groups[f["domain"], f["series"], f["forecaster"]].append(f)
    out = []
    for (domain, name, who), group in groups.items():

        def error(column, group=group):
            return float(np.mean([abs(f[column] / f["actual"] - 1) for f in group]))

        count, free_from = 0, -math.inf
        for start, end in sorted(
            {(f["last_known_year"], f["year"]) for f in group}, key=lambda w: w[::-1]
        ):
            if start >= free_from:
                count, free_from = count + 1, end
        out.append(
            {
                "domain": domain,
                "series": name,
                "forecaster": who,
                "forecasts": len(group),
                "vintages": len({f["made_in"] for f in group}),
                "windows": count,
                "mape": error("forecast"),
                "no_change_mape": error("last_known"),
                "too_high": float(
                    np.mean([f["forecast"] > f["actual"] for f in group])
                ),
            }
        )
    return out


def learning_rates(series: dict[tuple[str, str], Series]) -> list[Row]:
    """Fall in cost for each doubling of volume, over the whole of each series."""
    out = []
    for (domain, name), one in series.items():
        if not one.kind.volume:
            continue
        cost, volume = one.actual(), series[domain, one.kind.volume].actual()
        years = sorted(set(cost) & set(volume))
        slope, error, _ = learning_slope(
            np.array([cost[y] for y in years]), np.array([volume[y] for y in years])
        )
        low, mid, high = (1 - 2 ** (slope + z * error) for z in (1.28, 0, -1.28))
        out.append(
            {
                "domain": domain,
                "series": name,
                "years": f"{years[0]}-{years[-1]}",
                "p10": low,
                "p50": mid,
                "p90": high,
            }
        )
    return out


# --- Forward runs ---


def _flat(level, sd, rng, first_sd=None):
    """Flat median from `level`, with yearly shocks from the second year on."""
    steps = rng.normal(0, sd, (len(level), len(causal.YEARS)))
    steps[:, 0] *= 0 if first_sd is None else first_sd / sd
    return level[:, None] * np.exp(np.cumsum(steps, axis=1))


def forward(register: dict[str, Any], n: int) -> tuple[list[Row], list[Row]]:
    """Every rung on the two required outputs, and what moves the causal model."""
    register = {**copy.copy(register), "samples": n}
    seed = register["seed"]
    lines = {
        k: np.stack(list(v.values()), 1) for k, v in baseline.run(register).items()
    }

    def stream(name):
        return np.random.default_rng([seed, crc32(f"flat/{name}".encode())])

    human, industrial = values(register, "humanoid"), values(register, "industrial")
    later = industrial["growth_after_2026"]["log_sd"]
    first = industrial["growth_2026"].get("log_sd", later)
    installed = np.full(n, float(industrial["installed_2025"]))
    base = {
        NO_CHANGE: {
            "humanoid": _flat(
                lines["humanoid"][:, 0], human["annual_log_sd"], stream("humanoid")
            ),
            "industrial": _flat(installed, later, stream("industrial"), first),
        },
        TREND: lines,
    }
    # Each step adds one thing to the one before, on the same random draws.
    steps = [
        (SUPPLY, causal.SUPPLY_ONLY),
        ("+ AI progress", Loops(data=False, capital="off")),
        ("+ data loop", Loops(capital="off")),
        (FULL, Loops()),
        (FULL_CAPITAL, Loops(capital="loop")),
        ("full, no supply limits", Loops(supply_limits=False)),
    ]
    shipments, copied = {}, None
    for label, loops in steps:
        result = causal.simulate(register, loops, n)
        shipments[label] = result.humanoid_shipments
        copied = result.industrial_installations
    for label in (SUPPLY, FULL, FULL_CAPITAL):
        base[label] = {"humanoid": shipments[label], "industrial": copied}

    rows = []
    for model, outputs in base.items():
        for name, sample in outputs.items():
            low, mid, high = analysis.quantiles(sample)
            for y, year in enumerate(causal.YEARS):
                rows.append(
                    {
                        "series": name,
                        "model": model,
                        "year": year,
                        "p10": float(low[y]),
                        "p50": float(mid[y]),
                        "p90": float(high[y]),
                        "distance": analysis.distance(sample[:, y], lines[name][:, y]),
                        "copied": name == "industrial"
                        and model not in (NO_CHANGE, TREND),
                    }
                )
    causes = [
        _cause("trend line to cost and supply", lines["humanoid"], shipments[SUPPLY])
    ]
    order = [label for label, _ in steps[:4]]
    for before, after in zip(order, order[1:], strict=False):
        label = "+ random slump" if after == FULL else after
        causes.append(_cause(label, shipments[before], shipments[after]))
    causes.append(
        _cause("capital loop for slump", shipments[FULL], shipments[FULL_CAPITAL])
    )
    causes.append(
        _cause("remove supply limits", shipments[FULL], shipments[steps[-1][0]])
    )
    return rows, causes


def _cause(label: str, before: np.ndarray, after: np.ndarray) -> Row:
    row: Row = {"change": label}
    for year in (2027, 2030, 2035):
        y = causal.YEARS.index(year)
        a, b = before[:, y], after[:, y]
        row[f"before_{year}"] = float(np.median(a))
        row[f"after_{year}"] = float(np.median(b))
        row[f"distance_{year}"] = analysis.distance(a, b)
    return row
