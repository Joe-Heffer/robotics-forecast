"""The links of the causal model as a list indexed by year.

A link says that its cause in one year can change its effect `lag` years later, from
`first` onwards. An effect that no chain of links reaches must not move at all, and
tests/test_links.py checks this with paired runs. The tests show that the code
matches this list. They do not show that the list is right about the world.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from .causal import YEARS, Loops

START = YEARS[0]
SIMULATED = START + 1  # deliveries in the first year are observed, not simulated


@dataclass(frozen=True)
class Link:
    cause: str
    effect: str
    lag: int = 0
    first: int = START  # first year in which the effect can move
    part: str | None = None  # the part of the model that must be switched on


# Variables cover mobile robots only. Fixed arms act on them through `demand`.
# `orders` are all robots wanted, `data` is robot-hours to date and `output` is
# robots built to date.
VARIABLES = (
    Link("mtbi", "supervision"),
    Link("mtbi", "unit_cost"),
    Link("mtbi", "payback"),
    Link("mtbi", "paid_hours"),
    Link("mtbi", "data"),
    Link("production_cost", "unit_cost"),
    Link("production_cost", "payback"),
    Link("production_cost", "other_uses", first=SIMULATED),
    Link("unit_cost", "demand"),
    Link("payback", "demand"),
    Link("demand", "orders", first=SIMULATED),
    Link("other_uses", "orders", first=SIMULATED),
    Link("other_uses", "other_uses", lag=1),
    Link("orders", "units", first=SIMULATED),
    Link("orders", "shipments", first=SIMULATED),
    Link("orders", "assembly", lag=1, part="supply_limits"),
    Link("orders", "components", lag=2),
    Link("assembly", "assembly", lag=1),
    Link("assembly", "units", first=SIMULATED, part="supply_limits"),
    Link("assembly", "shipments", first=SIMULATED, part="supply_limits"),
    Link("components", "components", lag=1),
    Link("components", "units", first=SIMULATED, part="supply_limits"),
    Link("components", "shipments", first=SIMULATED, part="supply_limits"),
    Link("units", "stock"),
    Link("stock", "stock", lag=1),
    Link("stock", "paid_hours"),
    Link("stock", "data"),
    Link("stock", "demand", lag=1),
    Link("shipments", "data"),
    Link("data", "data", lag=1),
    Link("data", "mtbi", lag=1, part="data"),
    Link("units", "output"),
    Link("shipments", "output"),
    Link("output", "output", lag=1),
    Link("output", "production_cost", lag=1, part="cost"),
    Link("shipments", "funding", lag=1, part="capital_loop"),
    Link("funding", "funding", lag=1),
    Link("funding", "mtbi", lag=1, part="ai_progress"),
    Link("funding", "demand", first=SIMULATED),
    Link("funding", "other_uses", first=SIMULATED),
    Link("funding", "assembly", lag=1),
    Link("funding", "components", lag=2),
)

# Where each input enters. Only inputs used in the tests or the diagram are listed.
INPUTS = (
    Link("mtbi_2026", "mtbi"),
    Link("mtbi_annual_growth", "mtbi", first=SIMULATED, part="ai_progress"),
    Link("mtbi_ceiling", "mtbi", first=SIMULATED),
    Link("wage", "unit_cost"),
    Link("wage", "payback"),
    Link("integration_cost", "unit_cost"),
    Link("integration_cost", "payback"),
    Link("humanoid_cost_2026", "production_cost"),
    Link("learning_rate", "production_cost", first=SIMULATED, part="cost"),
    Link("learning_rate", "production_cost", first=SIMULATED, part="time_trend"),
    Link("cost_trend_share", "production_cost", first=SIMULATED, part="time_trend"),
    Link("payback_limit", "demand"),
    Link("certification_year", "demand"),
    Link("adoption_external", "demand"),
    Link("other_use_growth", "other_uses", first=SIMULATED),
    Link("assembly_capacity_2026", "assembly", part="supply_limits"),
    Link("component_capacity_2026", "components"),
    Link("component_export_control", "units", first=SIMULATED, part="supply_limits"),
    Link(
        "component_export_control", "shipments", first=SIMULATED, part="supply_limits"
    ),
)

LINKS = VARIABLES + INPUTS

# Each arrow in the diagram of docs/causal-model.md, and the link that carries it.
# `tests/test_links.py` fails if the diagram gains or loses an arrow.
DIAGRAM = {
    ("A", "C"): ("mtbi_annual_growth", "mtbi"),
    ("D", "C"): ("data", "mtbi"),
    ("C", "E"): ("mtbi", "unit_cost"),
    ("P", "E"): ("production_cost", "unit_cost"),
    ("W", "E"): ("wage", "unit_cost"),
    ("E", "M"): ("unit_cost", "demand"),
    ("M", "O"): ("orders", "units"),
    ("S", "O"): ("assembly", "units"),
    ("K", "S"): ("funding", "assembly"),
    ("K", "A"): ("funding", "mtbi"),
    ("R", "M"): ("certification_year", "demand"),
    ("R", "S"): ("component_export_control", "units"),
    ("O", "D"): ("stock", "data"),
    ("O", "P"): ("output", "production_cost"),
    ("O", "K"): ("shipments", "funding"),
    ("O", "T"): ("orders", "shipments"),
    ("X", "T"): ("other_uses", "orders"),
}


def switched_on(loops: Loops) -> set[str | None]:
    """Names of the parts that a run uses."""
    parts = {
        "data": loops.data,
        "cost": loops.cost,
        "ai_progress": loops.ai_progress,
        "supply_limits": loops.supply_limits,
        "time_trend": loops.time_trend,
        "capital_loop": loops.capital == "loop",
    }
    return {None, *(name for name, on in parts.items() if on)}


def earliest(cause: str, loops: Loops, links: Iterable[Link] = LINKS) -> dict[str, int]:
    """First year in which each variable can respond to a change in `cause`.

    Variables that never respond by the last year are left out.
    """
    active = switched_on(loops)
    used = [link for link in links if link.part in active]
    found = {cause: START}
    changed = True
    while changed:
        changed = False
        for link in used:
            if link.cause not in found:
                continue
            year = max(found[link.cause] + link.lag, link.first)
            if year <= YEARS[-1] and year < found.get(link.effect, 9999):
                found[link.effect] = year
                changed = True
    del found[cause]
    return found
