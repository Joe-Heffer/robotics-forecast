"""Prior check and history match for the causal model.

The model starts in 2026, so it cannot be run over 2022 to 2025. Each target below
compares something a run implies for 2025 or 2026 with a published figure. Runs that
disagree get less weight. Targets and errors are in the `fit` section of
assumptions.yaml.
"""

from dataclasses import dataclass, fields, replace
from datetime import date
from typing import Any

import numpy as np

from . import causal
from .analysis import MATERIAL_DISTANCE, distance, quantiles
from .assumptions import values
from .causal import REGIONS, TYPES

Row = dict[str, Any]
P10_TO_P90 = 2 * 1.2815515655446004  # in standard deviations


@dataclass
class Target:
    """One comparison. `z` is each run's error in standard deviations."""

    name: str
    observed: float  # average over runs, where it depends on the run's inputs
    implied: np.ndarray
    z: np.ndarray
    kind: str  # "match", or "at most" for a one-sided limit


@dataclass
class Fit:
    result: causal.Result
    index: np.ndarray  # the prior run behind each fitted run
    weight: np.ndarray
    rejected: list[Row]
    targets: list[Target]
    skipped: list[str]
    inputs: list[Row]

    @property
    def effective_runs(self) -> float:
        return effective(self.weight)


def effective(weight: np.ndarray) -> float:
    """Number of equally weighted runs that would be as informative."""
    return float(weight.sum() ** 2 / (weight**2).sum())


def _known_on(entry: dict[str, Any]) -> date:
    found = entry.get("known_on", entry.get("last_verified"))
    return found if isinstance(found, date) else date.fromisoformat(str(found))


def check_cutoff(register: dict[str, Any], cutoff: date) -> None:
    """Refuse a cutoff earlier than the data that the model starts from."""
    for section in ("humanoid", "causal"):
        for name, entry in register[section].items():
            if "data_ref" in entry and _known_on(entry) > cutoff:
                raise ValueError(
                    f"{section}.{name} rests on data from {_known_on(entry)}, "
                    f"after the cutoff of {cutoff}"
                )


def prior_check(prior: causal.Result, limits: dict[str, float]):
    """Runs that pass every limit, and the number that fail each one."""
    ships = prior.humanoid_shipments
    change = np.abs(np.diff(np.log(ships), axis=1)).max(axis=1)
    made = prior.production_cost[:, 0, 0]
    failed = {
        f"More than {limits['shipments'] / 1000:g} million humanoids in a year": (
            ships.max(axis=1) > limits["shipments"]
        ),
        f"Shipments change more than {limits['yearly_change']:g}-fold in a year": (
            change > np.log(limits["yearly_change"])
        ),
        f"MTBI above {limits['mtbi']:,.0f} hours for a humanoid by 2035": (
            prior.mtbi[:, -1, 0].max(axis=1) > limits["mtbi"]
        ),
        f"A humanoid's useful hour costs under US${limits['useful_hour_cost']:g}": (
            prior.cost[:, :, :, 0].min(axis=(1, 2, 3)) < limits["useful_hour_cost"]
        ),
        "A 2026 humanoid costs under "
        f"US${limits['robot_cost_low']:,.0f} or over "
        f"US${limits['robot_cost_high']:,.0f} to make": (
            (made < limits["robot_cost_low"]) | (made > limits["robot_cost_high"])
        ),
    }
    kept = ~np.any(list(failed.values()), axis=0)
    rows = [{"rule": k, "share": float(v.mean())} for k, v in failed.items()]
    return kept, [*rows, {"rule": "Any of these", "share": float((~kept).mean())}]


def implied_growth(prior: causal.Result, shipped_2025: float) -> np.ndarray:
    """Log growth in shipments from 2025 to 2026 under the model's own equations.

    Growth in other uses, which are about four in five humanoids, stands for the
    total. Each year's growth is a fixed share of the year before, so 2026 is one
    step back from 2027. The effect of falling prices follows Wright's law.
    """
    p = prior.inputs
    growth = p["other_use_growth"] / p["other_use_growth_decay"]
    if not (prior.loops.cost or prior.loops.time_trend):
        return growth
    built = p["shipments_2026"]
    # simulate() takes 35% of the 2026 figure as output before 2026.
    middle_2025 = np.maximum(built * 0.35 - shipped_2025 / 2, shipped_2025 / 2)
    volume = middle_2025 / (built * 0.85)
    floor = p["cost_floor_share"]
    learning, trend = causal.cost_curve(p, prior.loops)
    cost_2025 = floor + (1 - floor) * volume**-learning * np.exp(trend)  # 2026 = 1
    return growth + p["other_use_price_elasticity"] * np.log(cost_2025)


def _at_most(name, implied, limit, log_sd) -> Target:
    """A one-sided target: runs are marked down only for going over the limit."""
    limit = np.broadcast_to(limit, implied.shape)
    ratio = np.divide(
        implied, limit, out=np.full(len(implied), np.inf), where=limit > 0
    )
    excess = np.log(np.maximum(ratio, 1))
    return Target(name, float(limit.mean()), implied, excess / log_sd, "at most")


def targets(
    register: dict[str, Any], prior: causal.Result, cutoff: date
) -> tuple[list[Target], list[str]]:
    """The comparisons that the cutoff allows, and the names of those it does not."""
    entries, v, p = register["fit"], values(register, "fit"), prior.inputs
    found, skipped = [], []

    three = sum(p[f"v1_region_split.{r}"] for r in REGIONS)
    paid = p["shipments_2026"] * p["v1_share_of_shipments"] * three
    # Payback alone cannot have called for more humanoids than were delivered for
    # paid work. Fewer is no contradiction: pilots are bought for other reasons.
    found.append(
        _at_most(
            "Humanoids that would pay back, 2026",
            prior.economic_demand_2026,
            paid * p["paid_share_2026"],
            v["paid_demand_log_sd"],
        )
    )
    name = "Growth in humanoid shipments, 2025 to 2026"
    if _known_on(entries["humanoids_2025"]) <= cutoff:
        implied = implied_growth(prior, v["humanoids_2025"])
        seen = np.log(p["shipments_2026"] / v["humanoids_2025"])
        sd = np.sqrt(
            v["humanoids_2025_log_sd"] ** 2
            + v["growth_model_log_sd"] ** 2
            + p["annual_log_sd"] ** 2
        )
        observed = float(np.exp(seen.mean()))
        found.append(
            Target(name, observed, np.exp(implied), (implied - seen) / sd, "match")
        )
    else:
        skipped.append(name)
    arm = TYPES.index("fixed_arm")
    for i, region in enumerate(REGIONS):
        name = f"Fixed arms for V1 tasks, 2026, {region}"
        entry = f"installations_2025_{region}"
        if _known_on(entries[entry]) <= cutoff:
            # The IFR counts every industrial robot, so a part cannot exceed it.
            arms = prior.v1_units[:, 0, i, arm]
            sd = v["installations_log_sd"]
            found.append(_at_most(name, arms, v[entry], sd))
        else:
            skipped.append(name)
    return found, skipped


def capability_what_if(register: dict[str, Any], prior: causal.Result) -> np.ndarray:
    """Squared error against this project's own guesses at past `MTBI`.

    Fitting to guesses adds no evidence, so this never enters the match.
    """
    p, total = prior.inputs, 0.0
    for year, spec in values(register, "fit")["mtbi_anchors"].items():
        low, high = np.log(spec["p10"]), np.log(spec["p90"])
        implied = np.log(p["mtbi_2026"]) - (2026 - year) * np.log(
            p["mtbi_annual_growth"]
        )
        total = total + ((implied - (low + high) / 2) / (high - low) * P10_TO_P90) ** 2
    return total


def weights(kept: np.ndarray, found: list[Target], error_scale: float = 1.0):
    """Weights that sum to one. `error_scale` widens or narrows every error."""
    square = sum((t.z / error_scale) ** 2 for t in found)
    weight = np.where(kept, np.exp(-0.5 * square), 0.0)
    if not weight.sum() > 0:
        raise ValueError("every run contradicts the prior check or the history")
    return weight / weight.sum()


def resample(weight: np.ndarray, seed: int) -> np.ndarray:
    """Systematic resampling, which adds less noise than independent draws."""
    n = len(weight)
    rng = np.random.default_rng([seed, 1])
    points = (rng.random() + np.arange(n)) / n
    return np.minimum(np.searchsorted(np.cumsum(weight), points), n - 1)


def select(result: causal.Result, index: np.ndarray) -> causal.Result:
    """The chosen runs. A run depends only on its inputs, so none is repeated.

    Industrial installations are copied from the baseline, whose runs are separate.
    """
    changes: dict[str, Any] = {"inputs": causal.resample(result.inputs, index)}
    for f in fields(result):
        value = getattr(result, f.name)
        if isinstance(value, np.ndarray) and f.name != "industrial_installations":
            changes[f.name] = value[index]
    return replace(result, **changes)


def _identify(register, inputs, index, loops) -> list[Row]:
    """How far the match moves each uncertain input, and whether it narrows it."""
    rows = []
    for name, value in inputs.items():
        if name.split(".")[0] not in register["causal"]:
            continue
        if name in causal.TIME_TREND_INPUTS and not loops.time_trend:
            continue
        if not isinstance(value, np.ndarray) or np.ptp(value) == 0:
            continue
        before, after = quantiles(value), quantiles(value[index])
        moved = distance(value, value[index])
        rows.append(
            {
                "input": name,
                "status": register["causal"][name.split(".")[0]]["status"],
                "before": before.tolist(),
                "after": after.tolist(),
                "width": float((after[2] - after[0]) / (before[2] - before[0])),
                "distance": moved,
                "informed": moved >= MATERIAL_DISTANCE,
            }
        )
    return sorted(rows, key=lambda row: -row["distance"])


def fit(
    register: dict[str, Any],
    prior: causal.Result,
    cutoff: date | None = None,
    error_scale: float = 1.0,
) -> Fit:
    """Reject absurd runs, weight the rest by history, and resample them."""
    cutoff = cutoff or register["fit_cutoff"]
    check_cutoff(register, cutoff)
    kept, rejected = prior_check(prior, values(register, "fit")["prior_limits"])
    found, skipped = targets(register, prior, cutoff)
    weight = weights(kept, found, error_scale)
    index = resample(weight, register["seed"])
    return Fit(
        result=select(prior, index),
        index=index,
        weight=weight,
        rejected=rejected,
        targets=found,
        skipped=skipped,
        inputs=_identify(register, prior.inputs, index, prior.loops),
    )
