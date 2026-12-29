"""Run the models with a visitor's choices, for the Assumption Explorer.

The site loads this file and the models into the browser with Pyodide, so there is
one version of the code. Keep imports to numpy, PyYAML and the modules in MODULES.
"""

import copy
import json
from dataclasses import dataclass
from typing import Any

import numpy as np

from . import analysis, assumptions, baseline, calibration, causal, scenarios, sdl
from .causal import LIMITS, MOBILE, REGIONS, YEARS

RUNS = 2000
MODULES = (
    "__init__",
    "analysis",
    "assumptions",
    "baseline",
    "calibration",
    "causal",
    "explorer",
    "scenarios",
    "scoring",
    "sdl",
)
Row = dict[str, Any]


@dataclass(frozen=True)
class Control:
    """An input a visitor can change.

    Each step replaces the input's range with one value. For inputs split by region
    or component, a step multiplies every entry and keeps any range.
    """

    name: str
    label: str
    unit: str
    steps: tuple[float, ...]
    multiply: bool = False


# Chosen from the sensitivity ranking, plus wages, parts capacity and learning, which
# visitors are likely to dispute.
CONTROLS = (
    Control("mtbi_2026", "Reliability in 2026", "hours", (0.5, 1, 2, 4, 8)),
    Control(
        "mtbi_annual_growth",
        "Yearly growth in reliability",
        "times",
        (1, 1.25, 1.5, 1.75, 2, 2.5),
    ),
    Control(
        "mtbi_ceiling", "Limit on reliability", "hours", (30, 100, 400, 1500, 5000)
    ),
    Control(
        "monitoring_half_mtbi",
        "Reliability at which one person can watch two robots",
        "hours",
        (0.3, 0.6, 1.2, 2.5, 5),
    ),
    Control("scheduled_hours", "Hours worked a week", "hours", (40, 60, 80, 120, 140)),
    Control(
        "integration_cost",
        "Set-up cost for each robot",
        "US$",
        (5000, 10000, 25000, 60000, 100000),
    ),
    Control(
        "learning_rate",
        "Fall in cost when output doubles",
        "%",
        (0.05, 0.1, 0.15, 0.2, 0.25),
    ),
    Control(
        "component_capacity_2026",
        "Parts capacity in 2026",
        "times",
        (0.5, 0.75, 1.5, 2, 4),
        True,
    ),
    Control(
        "component_growth_limit",
        "Fastest yearly growth in parts capacity",
        "%",
        (0.2, 0.4, 0.6, 1, 2),
    ),
    Control(
        "other_use_growth",
        "Growth in other uses, 2027 (log)",
        "",
        (0, 0.2, 0.4, 0.6, 0.8),
    ),
    Control("wage", "Wages", "times", (0.75, 0.9, 1.1, 1.25, 1.5), True),
)


def show(control: Control, value: float) -> str:
    if control.unit == "%":
        return f"{value:.0%}"
    if control.unit == "US$":
        return f"US${value:,.0f}"
    if control.unit == "times":
        return f"× {value:g}"
    return f"{value:,g} {control.unit}".strip()


def default_label(control: Control, spec: Any) -> str:
    """What the register assumes, in words."""
    if control.multiply or not isinstance(spec, dict):
        return "As assumed"
    ends = ("p10", "p90") if "p10" in spec else ("low", "high")
    low, high = (show(control, spec[k]) for k in ends)
    return f"Range: {low} to {high}"


def overrides(register: Row, choices: dict[str, Any]) -> dict[str, Any]:
    """Causal inputs for a set of choices.

    `policy` names a regime. `lab_feedback` is not an input, so `run` handles it.
    """
    known = {c.name: c for c in CONTROLS}
    specs = assumptions.values(register, "causal")
    out: dict[str, Any] = dict(causal.regime(register, choices.get("policy") or None))
    for name, value in choices.items():
        if name == "policy" or value is None:
            continue
        if name == "lab_feedback":
            if value not in ("", "on", False, True):
                raise ValueError(f"lab_feedback: {value} is not one of the choices")
            continue
        if name not in known:
            raise ValueError(f"unknown input {name}")
        if value not in known[name].steps:
            raise ValueError(f"{name}: {value} is not one of the choices")
        scale = known[name].multiply
        out[name] = _times(specs[name], value) if scale else float(value)
    return out


def _times(spec: Any, factor: float) -> Any:
    if isinstance(spec, dict):
        return {k: _times(v, factor) for k, v in spec.items()}
    return spec * factor


KPIS = (
    # key, label, unit, how to read it from a result
    (
        "shipments",
        "Humanoid shipments, all uses",
        "robots",
        lambda r: r.humanoid_shipments * 1000,
    ),
    (
        "paid_hours",
        "Paid autonomous robot-hours",
        "million hours",
        scenarios.paid_hours,
    ),
    ("mtbi", "Reliability (MTBI)", "hours", lambda r: r.mtbi[:, :, 0, 0]),
    (
        "us_cost",
        "US cost per useful hour",
        "US$",
        lambda r: r.cost[:, :, REGIONS.index("us"), 0, 0],
    ),
    (
        "us_payback",
        "US payback period",
        "months",
        lambda r: r.payback[:, :, REGIONS.index("us"), 0, 0],
    ),
    ("supervision", "Supervision", "min per hour", lambda r: r.supervision[:, :, 0, 0]),
    (
        "production_cost",
        "Humanoid production cost",
        "US$",
        lambda r: r.production_cost[:, :, 0],
    ),
    (
        "component_ceiling",
        "Humanoids that parts allow",
        "robots",
        lambda r: analysis.component_ceiling(r) * 1000,
    ),
)


def _rounded(values: Any) -> Any:
    """Four significant figures. Infinite values become None."""
    if isinstance(values, np.ndarray):
        values = values.tolist()
    if isinstance(values, list):
        return [_rounded(v) for v in values]
    return float(f"{values:.4g}") if np.isfinite(values) else None


def _fan(sample: np.ndarray) -> Row:
    low, mid, high = analysis.quantiles(sample)
    return {"p10": _rounded(low), "p50": _rounded(mid), "p90": _rounded(high)}


def run(register: Row, choices: dict[str, Any] | None = None, n: int = RUNS) -> Row:
    """Everything the explorer shows for one set of choices."""
    changed = overrides(register, choices or {})
    # Each input has its own stream, so both runs share every other draw.
    inputs = causal.draw(register, n, changed)
    boost = None
    if (choices or {}).get("lab_feedback") in (True, "on"):
        boost = sdl.build_hardware_boost(sdl.simulate(register, n=n))
    full = causal.simulate(register, inputs=inputs, hardware_boost=boost)
    supply = calibration.widen(
        causal.simulate(register, causal.SUPPLY_ONLY, inputs=inputs)
    )
    small = {**copy.copy(register), "samples": n}
    trend = np.stack(list(baseline.run(small)["humanoid"].values()), axis=1) * 1000
    units = full.v1_units[..., : len(MOBILE)]
    mobile = units.sum(axis=(2, 3))[..., None]
    region_units = units.sum(axis=3)
    type_units = units.sum(axis=2)
    by_region = np.divide(
        region_units, mobile, out=np.zeros_like(region_units), where=mobile > 0
    )
    by_type = np.divide(
        type_units, mobile, out=np.zeros_like(type_units), where=mobile > 0
    )
    return {
        "years": list(YEARS),
        "kpis": {key: _fan(read(full)) for key, _, _, read in KPIS},
        "models": {
            "trend": _fan(trend),
            "supply": _fan(supply.humanoid_shipments * 1000),
            "full": _fan(full.humanoid_shipments * 1000),
        },
        "limits": {
            name: _rounded(share)
            for name, share in zip(
                LIMITS, analysis.binding_shares(full.binding_world).T, strict=True
            )
        },
        # Means of shares, so that each year adds up to one.
        "regions": {
            name: _rounded(by_region[:, :, i].mean(axis=0))
            for i, name in enumerate(REGIONS)
        },
        "types": {
            name: _rounded(by_type[:, :, i].mean(axis=0))
            for i, name in enumerate(MOBILE)
        },
        "scenarios": _rounded(scenarios.probabilities(scenarios.classify(full))),
    }


def run_json(path: str, choices: str) -> str:
    """Entry point for the browser."""
    return json.dumps(run(assumptions.load(path), json.loads(choices)))
