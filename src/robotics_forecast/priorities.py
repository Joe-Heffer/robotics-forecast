"""Where better evidence for each uncertain input would come from.

`issue` is the task that would gather it. `feasibility` is a rough judgement of how
easily an outside contributor could get usable evidence: high, medium or low.
"""

from dataclasses import dataclass

REPOSITORY = "https://github.com/Joe-Heffer/robotics-forecast/issues/"


@dataclass(frozen=True)
class Lead:
    issue: int
    feasibility: str
    evidence: str


_DATA, _SUPPLY, _RELIABILITY = 8, 9, 10
_ECONOMICS, _SUPPLY_MODEL, _CAPABILITY, _POLICY, _CAPITAL = 12, 13, 14, 15, 31

LEADS = {
    "v1_share_of_shipments": Lead(_DATA, "high", "Shipments by use, each quarter"),
    "mobile_manipulators_2026": Lead(_DATA, "medium", "IFR service robot counts"),
    "paid_share_2026": Lead(_DATA, "medium", "Customer announcements and filings"),
    "mtbi_2026": Lead(_RELIABILITY, "medium", "Intervention logs from deployments"),
    "mtbi_annual_growth": Lead(
        _RELIABILITY, "medium", "The same benchmark repeated in later years"
    ),
    "data_exponent": Lead(_CAPABILITY, "low", "Reliability against fleet hours"),
    "mtbi_ceiling": Lead(_RELIABILITY, "low", "Reliability of mature mobile robots"),
    "relative_speed_2026": Lead(_RELIABILITY, "high", "Timed cycles in site videos"),
    "relative_speed_limit": Lead(_RELIABILITY, "low", "Speed limits near people"),
    "speed_catch_up": Lead(_RELIABILITY, "medium", "Cycle times in later years"),
    "good_output_share": Lead(
        _RELIABILITY, "medium", "Scrap and rework rates at customer sites"
    ),
    "availability": Lead(
        _DATA, "medium", "Charging and maintenance logs from active fleets"
    ),
    "wage": Lead(_DATA, "high", "Pay in plants that buy robots, by region"),
    "scheduled_hours": Lead(_DATA, "medium", "Shift patterns at customer sites"),
    "intervention_minutes": Lead(_RELIABILITY, "medium", "Time to clear a fault"),
    "monitoring_half_mtbi": Lead(_RELIABILITY, "medium", "Robots per supervisor"),
    "addressable_scale": Lead(_DATA, "high", "Employment by occupation and task"),
    "humanoid_cost_2026": Lead(_SUPPLY, "high", "Parts costs and makers' accounts"),
    "mobile_manipulator_cost_2026": Lead(_SUPPLY, "high", "List prices and margins"),
    "integration_cost": Lead(_ECONOMICS, "medium", "Integrators' quotes"),
    "service_life": Lead(_DATA, "low", "Retirements from early fleets"),
    "payback_limit": Lead(_ECONOMICS, "high", "Surveys of automation buyers"),
    "adoption_external": Lead(
        _ECONOMICS, "medium", "Adoption curves of earlier warehouse robots"
    ),
    "adoption_imitation": Lead(
        _ECONOMICS, "medium", "Adoption curves of earlier warehouse robots"
    ),
    "learning_rate": Lead(_SUPPLY_MODEL, "medium", "Unit prices against output"),
    "cost_trend_share": Lead(
        _SUPPLY_MODEL, "medium", "Costs over periods when output did not grow steadily"
    ),
    "cost_trend_reference_growth": Lead(
        _SUPPLY_MODEL, "high", "Cumulative output behind published learning rates"
    ),
    "cost_floor_share": Lead(_SUPPLY, "medium", "Material content of the parts list"),
    "assembly_capacity_2026": Lead(_SUPPLY, "high", "Announced plant capacity"),
    "assembly_growth_limit": Lead(_SUPPLY_MODEL, "medium", "Past plant build times"),
    "component_capacity_2026": Lead(_SUPPLY, "medium", "Parts makers' filings"),
    "component_growth_limit": Lead(
        _SUPPLY_MODEL, "medium", "Growth of earlier parts industries"
    ),
    "other_use_growth": Lead(_DATA, "high", "Shipments by use, each quarter"),
    "other_use_growth_decay": Lead(
        _DATA,
        "medium",
        "Multi-year shipment series outside factories and warehouses",
    ),
    "other_use_price_elasticity": Lead(_DATA, "low", "Sales after price cuts"),
    "funding_response": Lead(_CAPITAL, "medium", "Venture funding and shipments"),
    "expected_growth": Lead(_CAPITAL, "medium", "Makers' published plans"),
    "certification_year": Lead(_POLICY, "high", "Progress of safety standards"),
    "section_232": Lead(_POLICY, "high", "US Commerce Department notices"),
    "annual_log_sd": Lead(_DATA, "high", "Year-to-year changes in shipments by use"),
    "humanoid.shipped_q4_2026": Lead(_DATA, "high", "Fourth-quarter shipment data"),
    "humanoid.slump": Lead(_CAPITAL, "low", "Past funding slumps in hardware"),
}


def lead(name: str) -> Lead:
    """The lead for an input, given its dotted name."""
    name = name.removeprefix("causal.")
    return LEADS.get(name) or LEADS[name.split(".")[0]]
