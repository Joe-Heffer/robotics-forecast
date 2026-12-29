"""Paired runs that check the code against the list of links.

Each input has its own random stream, so two runs that differ in one input share
every other draw. Any difference between them was caused by that input.
"""

import re
from pathlib import Path

import numpy as np
import pytest

from robotics_forecast import assumptions, causal, links
from robotics_forecast.causal import YEARS, Loops, simulate

ROOT = Path(__file__).parent.parent
N = 400
MOBILE = len(causal.MOBILE)

RUNS = {
    "default": Loops(),
    "no data loop": Loops(data=False),
    "no cost loop": Loops(cost=False),
    "capital loop": Loops(capital="loop"),
    "no supply limits": Loops(supply_limits=False),
    "supply only": causal.SUPPLY_ONLY,
    "time trend": Loops(time_trend=True),
    "time trend, no cost loop": Loops(time_trend=True, cost=False),
}

# A higher value for each input. All other inputs keep their draws.
RAISED = {
    "wage": {"china": 8.0, "us": 52.0, "europe": 44.0},
    "mtbi_2026": {"p10": 0.75, "p90": 12.0},
    "mtbi_annual_growth": {"p10": 1.5, "p90": 3.0},
    "mtbi_ceiling": {"p10": 60, "p90": 10000},
    "integration_cost": {"p10": 15000, "p90": 90000},
    "humanoid_cost_2026": {"p10": 31250, "p90": 75000},
    "learning_rate": {"low": 0.10, "mode": 0.20, "high": 0.30},
    "cost_trend_share": {"low": 0.5, "mode": 0.7, "high": 0.9},
    "payback_limit": {"low": 20, "mode": 32, "high": 48},
    "certification_year": {"china": 2032, "us": 2032, "europe": 2033},
    "adoption_external": {"p10": 0.01, "p90": 0.10},
    "other_use_growth": {"low": 0.25, "mode": 0.65, "high": 1.05},
    "assembly_capacity_2026": {"p10": 105, "p90": 240},
    "component_capacity_2026": {
        "motors": {"p10": 675, "p90": 2700},
        "reducers": {"p10": 225, "p90": 675},
        "roller_screws": {"p10": 150, "p90": 675},
        "hands": {"p10": 105, "p90": 450},
    },
    "component_export_control": 1,
}


@pytest.fixture(scope="module")
def register():
    return assumptions.load(ROOT / "assumptions.yaml")


@pytest.fixture(scope="module")
def runs(register):
    """Simulated results, kept so that each case runs only once."""
    kept = {}

    def get(loops: Loops, name: str | None = None) -> dict[str, np.ndarray]:
        if (loops, name) not in kept:
            # Early in every region, so that raising it delays every run.
            overrides = {"certification_year": dict.fromkeys(causal.REGIONS, 2028)}
            if name:
                overrides[name] = RAISED[name]
            kept[loops, name] = observed(
                simulate(register, loops, N, overrides=overrides)
            )
        return kept[loops, name]

    return get


def observed(r: causal.Result) -> dict[str, np.ndarray]:
    """Variables that a run reports, with the axes (run, year, everything else)."""
    found = {
        "mtbi": r.mtbi[:, :, :MOBILE],
        "supervision": r.supervision[:, :, :MOBILE],
        "production_cost": r.production_cost,
        "unit_cost": r.cost[:, :, :, :MOBILE],
        "payback": r.payback[:, :, :, :MOBILE],
        "demand": r.v1_demand[..., :MOBILE],
        "units": r.v1_units[..., :MOBILE],
        "shipments": r.humanoid_shipments,
        "paid_hours": r.paid_hours[..., :MOBILE],
        "components": r.component_ceiling,
        "funding": r.funding,
    }
    return {k: v.reshape(N, len(YEARS), -1) for k, v in found.items()}


def first_change(a: np.ndarray, b: np.ndarray) -> int | None:
    """First year in which any run differs at all."""
    years = np.flatnonzero((a != b).any(axis=(0, 2)))
    return YEARS[years[0]] if len(years) else None


@pytest.mark.parametrize("label", RUNS)
@pytest.mark.parametrize("name", RAISED)
def test_effects_appear_only_where_the_links_allow(runs, label, name):
    loops = RUNS[label]
    before, after = runs(loops), runs(loops, name)
    allowed = links.earliest(name, loops)
    for variable in before:
        seen = first_change(before[variable], after[variable])
        if variable not in allowed:
            assert seen is None, f"{name} moved {variable} in {seen}"
        elif seen is not None:
            assert seen >= allowed[variable], f"{name} moved {variable} in {seen}"


@pytest.mark.parametrize("label", ["default", "capital loop"])
def test_every_chain_of_links_has_an_effect(runs, label):
    """Otherwise the list could name links that the code does not have."""
    loops = RUNS[label]
    for name in RAISED:
        before, after = runs(loops), runs(loops, name)
        for variable in set(before) & set(links.earliest(name, loops)):
            seen = first_change(before[variable], after[variable])
            assert seen is not None, f"{name} never moved {variable}"


def test_wages_reach_reliability_only_through_deployment(runs):
    """The example in issue #56, checked directly and not through the list."""
    before, after = runs(Loops()), runs(Loops(), "wage")
    seen = first_change(before["mtbi"], after["mtbi"])
    paid = first_change(before["units"], after["units"])
    assert paid is not None and seen is not None and seen > paid
    off = Loops(data=False)
    np.testing.assert_array_equal(runs(off)["mtbi"], runs(off, "wage")["mtbi"])


# Input raised, variable, year, and the direction its average should move.
DIRECTIONS = [
    ("wage", "payback", 2026, -1),
    ("wage", "demand", 2030, 1),
    ("wage", "paid_hours", 2035, 1),
    ("wage", "mtbi", 2035, 1),
    ("mtbi_2026", "supervision", 2026, -1),
    ("mtbi_2026", "unit_cost", 2026, -1),
    ("mtbi_2026", "demand", 2030, 1),
    ("mtbi_annual_growth", "mtbi", 2027, 1),
    ("mtbi_annual_growth", "unit_cost", 2030, -1),
    ("mtbi_annual_growth", "paid_hours", 2035, 1),
    ("mtbi_ceiling", "mtbi", 2035, 1),
    ("integration_cost", "unit_cost", 2026, 1),
    ("integration_cost", "demand", 2030, -1),
    ("humanoid_cost_2026", "unit_cost", 2026, 1),
    ("humanoid_cost_2026", "shipments", 2035, -1),
    ("learning_rate", "production_cost", 2030, -1),
    ("learning_rate", "shipments", 2035, 1),
    ("payback_limit", "demand", 2030, 1),
    ("certification_year", "demand", 2030, -1),
    ("adoption_external", "paid_hours", 2030, 1),
    ("other_use_growth", "shipments", 2030, 1),
    ("other_use_growth", "production_cost", 2030, -1),
    # Humanoids for other uses compete for the same parts and factories.
    ("other_use_growth", "units", 2030, -1),
    ("assembly_capacity_2026", "shipments", 2030, 1),
    ("component_capacity_2026", "components", 2026, 1),
    ("component_capacity_2026", "shipments", 2030, 1),
    ("component_export_control", "units", 2035, -1),
]


@pytest.mark.parametrize(("name", "variable", "year", "sign"), DIRECTIONS)
def test_effects_have_the_expected_direction(runs, name, variable, year, sign):
    y = YEARS.index(year)
    before, after = (runs(Loops(), x)[variable][:, y] for x in (None, name))
    # Where a robot never pays back, payback is infinite. Compare its inverse.
    if variable == "payback":
        before, after, sign = 1 / before, 1 / after, -sign
    change = after.mean() - before.mean()
    assert np.sign(change) == sign


def test_links_are_well_formed():
    pairs = [(x.cause, x.effect, x.lag, x.part) for x in links.LINKS]
    assert len(set(pairs)) == len(pairs)
    parts = {x.part for x in links.LINKS}
    everything = Loops(capital="loop", time_trend=True)
    assert parts == links.switched_on(everything)
    # Within a year, causes must come before effects.
    same_year = {(x.cause, x.effect) for x in links.VARIABLES if x.lag == 0}
    left = {name for pair in same_year for name in pair}
    while left:
        ready = {x for x in left if not any(e == x and c in left for c, e in same_year)}
        assert ready, f"a loop within one year: {sorted(left)}"
        left -= ready


def test_every_arrow_in_the_diagram_has_a_link():
    text = (ROOT / "docs" / "causal-model.md").read_text(encoding="utf-8")
    diagram = text.split("```mermaid")[1].split("```")[0]
    arrows = set(re.findall(r"^\s*(\w)(?:\[.*?\])? --> (\w)", diagram, re.M))
    assert arrows == set(links.DIAGRAM)
    known = {(x.cause, x.effect) for x in links.LINKS}
    assert set(links.DIAGRAM.values()) <= known
