"""Causal model of robots in factories and warehouses, 2026 to 2035.

Arrays have the axes (run, region, robot type, task) unless stated otherwise.
Robots are in thousands, hours are weekly and money is in 2026 US dollars.
docs/causal-model.md explains the equations.
"""

import copy
import math
from dataclasses import dataclass, replace
from typing import Any
from zlib import crc32

import numpy as np

from . import baseline
from .assumptions import sample_distribution, values

YEARS = tuple(range(2026, 2036))
REGIONS = ("china", "us", "europe")
# Places that make robots. Those after the first three are not modelled as buyers.
MAKERS = (*REGIONS, "south_korea", "japan")
TYPES = ("humanoid", "mobile_manipulator", "fixed_arm")
MOBILE = TYPES[:2]
TASKS = ("tote_handling", "palletising", "machine_tending", "kitting_assembly")
COMPONENTS = ("reducers", "roller_screws", "hands", "motors")
LIMITS = ("demand", "assembly", *COMPONENTS, "export_controls")
WEEKS = 52
H95_FACTOR = -math.log(0.95)
OTHER_USE_HOURS = 1000  # hours a year per robot; other_use_data_weight scales it


@dataclass(frozen=True)
class Loops:
    """Feedback loops and links that can be switched off."""

    data: bool = True
    cost: bool = True
    # "random" is the baseline's single random slump. "loop" makes funding
    # respond to shipments. "off" holds funding constant.
    capital: str = "random"
    ai_progress: bool = True
    supply_limits: bool = True
    # Credits part of past cost falls to time instead of output. Off by default
    # until the evidence has been reviewed; see docs/cost-time-trend.md.
    time_trend: bool = False

    def __post_init__(self) -> None:
        if self.capital not in {"loop", "random", "off"}:
            raise ValueError("capital must be loop, random or off")


# Inputs that do nothing unless the time trend is on.
TIME_TREND_INPUTS = ("cost_trend_share", "cost_trend_reference_growth")

SUPPLY_ONLY = Loops(data=False, ai_progress=False, capital="off")


def cost_curve(inputs: dict[str, Any], loops: Loops) -> tuple[Any, Any]:
    """Learning exponent, and the yearly log fall in cost that is due to time.

    A learning rate fitted to past prices credits every fall to output. If output
    grew by `g` in logs each year, the fall was `exponent * g`. The time trend takes
    a share of that fall and the exponent keeps the rest, so none is counted twice.
    """
    exponent = -np.log2(1 - np.asarray(inputs["learning_rate"], dtype=float))
    if not loops.time_trend:
        return (exponent if loops.cost else 0.0 * exponent), 0.0 * exponent
    share = inputs["cost_trend_share"]
    trend = share * exponent * inputs["cost_trend_reference_growth"]
    return ((1 - share) * exponent if loops.cost else 0.0 * exponent), trend


def is_distribution(spec: dict) -> bool:
    return set(spec) in ({"p10", "p90"}, {"low", "mode", "high"})


def _draw(name: str, spec: Any, seed: int, n: int, out: dict[str, Any]) -> None:
    """Draw one input. Each has its own stream, so changing one leaves the rest."""
    if not isinstance(spec, dict):
        out[name] = float(spec)
    elif "type" in spec:
        rng = np.random.default_rng([seed, crc32(name.encode())])
        out[name] = sample_distribution(spec, rng, n)
    elif not is_distribution(spec):
        for key, value in spec.items():
            _draw(f"{name}.{key}", value, seed, n, out)
    else:
        rng = np.random.default_rng([seed, crc32(name.encode())])
        if "p10" in spec:
            if not 0 < spec["p10"] <= spec["p90"]:
                raise ValueError(f"{name}: need 0 < p10 <= p90")
            low, high = math.log(spec["p10"]), math.log(spec["p90"])
            sd = (high - low) / (2 * 1.2815515655446004)
            out[name] = np.exp(rng.normal((low + high) / 2, sd, n))
        else:
            out[name] = rng.triangular(spec["low"], spec["mode"], spec["high"], n)


def draw(
    register: dict[str, Any], n: int, overrides: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Draw every input. Keys are dotted names such as ``wage.us``."""
    specs = values(register, "causal")
    unknown = set(overrides or {}) - set(specs)
    if unknown:
        raise ValueError(f"unknown causal inputs: {sorted(unknown)}")
    specs.update(overrides or {})
    out: dict[str, Any] = {}
    for name, spec in specs.items():
        _draw(name, spec, register["seed"], n, out)

    def stream(name):
        return np.random.default_rng([register["seed"], crc32(name.encode())])

    # Shared with the baseline, so that both models start from the same 2026.
    human = values(register, "humanoid")
    q4, slump = human["shipped_q4_2026"], human["slump"]
    # Files from before named distributions leave out the type.
    out["shipments_2026"] = human["shipped_jan_sep_2026"] + sample_distribution(
        {"type": "triangular", **q4}, stream("q4"), n
    )
    rng = stream("slump")
    year = rng.integers(slump["first_year"], slump["last_year"] + 1, n)
    out["slump_year"] = np.where(rng.random(n) < slump["probability"], year, 0)
    out["slump_size"] = float(slump["log_drop"])
    rng = stream("section_232")
    first, last = (int(out[f"section_232.{k}_year"]) for k in ("first", "last"))
    year = rng.integers(first, last + 1, n)
    applies = rng.random(n) < out["section_232.probability"]
    out["section_232_year"] = np.where(applies, year, 9999)
    out["noise"] = stream("noise").normal(0, 1, (n, len(YEARS)))
    return out


def resample(inputs: dict[str, Any], index: np.ndarray) -> dict[str, Any]:
    return {k: v[index] if isinstance(v, np.ndarray) else v for k, v in inputs.items()}


def _axis(inputs: dict[str, Any], name: str, keys: tuple[str, ...], axis: int):
    """Stack the entries of a mapped input along one of the four axes."""
    parts = [np.reshape(inputs[f"{name}.{k}"], (-1, 1, 1, 1)) for k in keys]
    return np.concatenate(np.broadcast_arrays(*parts), axis=axis)


def _wide(x: Any) -> np.ndarray:
    return np.reshape(x, (-1, 1, 1, 1))


def _normal_cdf(x: np.ndarray) -> np.ndarray:
    """Logistic approximation, within 0.01 of the normal distribution."""
    return 1 / (1 + np.exp(-np.clip(1.702 * x, -500, 500)))


def supervision_minutes(mtbi, minutes, half_mtbi):
    """Human minutes per operating hour: putting faults right, plus watching."""
    helping = np.minimum(60, minutes / mtbi)
    watching = 60 / (1 + mtbi / half_mtbi)
    return np.minimum(60, helping + watching)


def unit_economics(
    *, wage, price, integration, hours, availability, mtbi, minutes, response,
    half_mtbi, speed, good, life, rate, maintenance, energy, supervisor_factor,
):  # fmt: skip
    """Cost per human-equivalent useful hour, and payback in months."""
    uptime = availability * mtbi / (mtbi + (minutes + response) / 60)
    operating = hours * uptime
    useful = operating * speed * good
    supervision = supervision_minutes(mtbi, minutes, half_mtbi)
    weekly_supervision = supervision / 60 * operating * wage * supervisor_factor
    # Labour to redo failed attempts. Their lost output is in `good`.
    rework = operating * speed * (1 - good) * wage
    running = (
        weekly_supervision + rework + price * maintenance / WEEKS + energy * operating
    )
    annuity = rate / (1 - (1 + rate) ** -life)
    cost = ((price + integration) * annuity / WEEKS + running) / useful
    saving = (useful * wage - running) * WEEKS / 12
    payback = np.where(
        saving > 0, (price + integration) / np.where(saving > 0, saving, 1), np.inf
    )
    return {
        "cost": cost,
        "payback": payback,
        "useful": useful,
        "operating": operating,
        "supervision": supervision,
    }


def target_shares(payback, cost, feasible, limit, spread, strength):
    """Share of each task's work each type would hold once adoption is complete.

    Shares sum to no more than one, because types compete for the same work.
    """
    with np.errstate(divide="ignore"):
        willing = _normal_cdf((np.log(limit) - np.log(payback)) / spread)
    reachable = np.minimum(1, feasible) * np.where(np.isfinite(payback), willing, 0)
    # Relative to the cheapest option, which avoids underflow.
    appeal = reachable * (cost / cost.min(axis=2, keepdims=True)) ** -strength
    total = appeal.sum(axis=2, keepdims=True)
    weight = np.divide(appeal, total, out=np.zeros_like(appeal), where=total > 0)
    return weight * reachable.max(axis=2, keepdims=True)


def assemble(orders, sourcing, capacity):
    """Fill orders (run, buyer) from factories (run, maker), and report the load.

    Orders a full factory cannot meet pass once to factories with room.
    """
    wanted = orders[:, :, None] * sourcing
    load = wanted.sum(axis=1)

    def fill(room, asked):
        ratio = np.ones_like(asked)
        return np.minimum(1, np.divide(room, asked, out=ratio, where=asked > 0))

    made = wanted * fill(capacity, load)[:, None, :]
    room = np.maximum(0, capacity - made.sum(axis=1))
    unmet = orders - made.sum(axis=2)
    route = sourcing * room[:, None, :]
    total = route.sum(axis=2, keepdims=True)
    route = np.divide(route, total, out=np.zeros_like(route), where=total > 0)
    second = np.maximum(0, unmet)[:, :, None] * route
    made += second * fill(room, second.sum(axis=1))[:, None, :]
    return made, load


def open_to_west(assembly, components, china_share, control, load, ordered):
    """Assembly capacity once China withholds a share of its components.

    Makers outside China can then use only the rest of the world's supply. They
    are assumed to build the average mix of robots. Also returns the runs in
    which this holds them below the capacity of their factories.
    """
    supply = components * (1 - china_share * control)
    # Robots that supply could make, set by the scarcest component.
    robots = np.divide(
        supply * ordered, load, out=np.full_like(load, np.inf), where=load > 0
    ).min(axis=1)
    west = np.arange(assembly.shape[1]) != MAKERS.index("china")
    usable = np.where(control[:, 0] > 0, robots, np.inf)
    west_cap = assembly[:, west].sum(axis=1)
    scale = np.minimum(
        1, np.divide(usable, west_cap, out=np.ones_like(west_cap), where=west_cap > 0)
    )
    return np.where(west, assembly * scale[:, None], assembly), scale < 1


def _expand(capacity, load, before, limit, funding, headroom, trend_cap, lead):
    """Capacity after one more year of building.

    Makers project recent growth in orders over the lead time, up to a cap, and
    build towards that. Orders in the current year alone would leave every
    growing market short of parts.
    """
    ratio = np.divide(load, before, out=np.ones_like(load), where=before > 0)
    expected = load * np.clip(ratio, 1, trend_cap) ** lead
    wanted = headroom * expected / capacity - 1
    return capacity * (1 + np.clip(wanted, 0, limit * funding))


@dataclass(frozen=True)
class HardwareBoost:
    """Optional (run, year) multipliers applied to V1 hardware parameters."""

    availability_mult: np.ndarray | None = None
    cost_floor_mult: np.ndarray | None = None
    speed_limit_mult: np.ndarray | None = None
    mtbi_ceiling_mult: np.ndarray | None = None
    service_life_mult: np.ndarray | None = None


@dataclass
class Result:
    """Simulated outputs. The second axis of every array is the year."""

    loops: Loops
    inputs: dict[str, Any]
    humanoid_shipments: np.ndarray  # worldwide, all uses, thousands
    other_shipments: np.ndarray  # humanoids for uses outside V1, worldwide, thousands
    industrial_installations: np.ndarray  # copied from the baseline, thousands
    v1_units: np.ndarray  # run, year, region, type; thousands
    v1_demand: np.ndarray  # as v1_units
    task_share: np.ndarray  # run, year, region, type, task; share of work done
    paid_hours: np.ndarray  # run, year, region, type; million hours a year
    mtbi: np.ndarray  # run, year, type, task
    supervision: np.ndarray  # as mtbi
    cost: np.ndarray  # run, year, region, type, task
    payback: np.ndarray  # as cost
    production_cost: np.ndarray  # run, year, mobile type
    component_ceiling: np.ndarray  # run, year, component; humanoid sets, thousands
    funding: np.ndarray  # run, year
    binding: np.ndarray  # run, year, region; index into LIMITS, for humanoids
    binding_world: np.ndarray  # run, year
    economic_demand_2026: np.ndarray  # humanoids that would pay back; see fitting


def simulate(
    register: dict[str, Any],
    loops: Loops | None = None,
    n: int | None = None,
    overrides: dict[str, Any] | None = None,
    inputs: dict[str, Any] | None = None,
    hardware_boost: HardwareBoost | None = None,
) -> Result:
    """Run the model. Pass `inputs` to reuse draws, for example after fitting."""
    loops = loops or Loops()
    n = n or register["causal_samples"]
    p = inputs if inputs is not None else draw(register, n, overrides)
    n = len(p["shipments_2026"])
    nr, nt, nk, ny = len(REGIONS), len(TYPES), len(TASKS), len(YEARS)

    def one(x):
        return np.broadcast_to(np.asarray(x, dtype=float), (n,))

    # Fixed over time
    wage_2026 = _axis(p, "wage", REGIONS, 1)
    wage_growth = _axis(p, "wage_growth", REGIONS, 1)
    work = np.concatenate(
        [_axis(p, f"addressable_workers.{r}", TASKS, 3) for r in REGIONS], axis=1
    ) * _axis(p, "worker_hours", REGIONS, 1)
    feasible = np.concatenate(
        [_axis(p, f"feasible_share.{t}", TASKS, 3) for t in TYPES], axis=2
    )
    # The shared error can raise the work available, never the feasible share.
    work = work * _wide(p["addressable_scale"])

    def by_type(mobile, fixed):
        mobile = np.broadcast_to(_wide(mobile), (n, 1, 1, 1))
        fixed = np.broadcast_to(_wide(fixed), (n, 1, 1, 1))
        return np.concatenate([mobile, mobile, fixed], axis=2)

    integration = by_type(p["integration_cost"], p["fixed_arm_integration"]) * _axis(
        p, "integration_cost_factor", REGIONS, 1
    )
    fixed_arm_price = _axis(p, "fixed_arm_price", REGIONS, 1)
    life = by_type(p["service_life"], p["fixed_arm_life"])
    raw_mtbi_2026 = (
        _wide(p["mtbi_2026"])
        * _axis(p, "mtbi_type_factor", MOBILE, 2)
        * _axis(p, "mtbi_task_factor", TASKS, 3)
    )
    certified = _axis(p, "certification_year", REGIONS, 1)
    subsidy = 1 - _axis(p, "purchase_subsidy", REGIONS, 1)
    # The last buyer is every humanoid outside V1: other uses and other regions.
    tariff = np.zeros((nr + 1, len(MAKERS)))
    for i, buyer in enumerate(REGIONS):
        for j, maker in enumerate(MAKERS):
            tariff[i, j] = p[f"tariff.{buyer}.{maker}"]
    preference = np.array([p[f"origin_preference.{r}"] for r in MAKERS])
    origin_cost = np.array([p[f"origin_cost.{r}"] for r in MAKERS])
    intensity = np.array(
        [[p[f"component_intensity.{t}.{c}"] for c in COMPONENTS] for t in MOBILE]
    )

    # State at the start of 2026
    observed = p["shipments_2026"]
    region_split = np.array([p[f"v1_region_split.{r}"] for r in REGIONS])
    v1_all = observed * p["v1_share_of_shipments"]
    v1_row_2026 = v1_all * (1 - region_split.sum())
    other_uses = observed - v1_all
    first = np.stack([v1_all, one(p["mobile_manipulators_2026"])], axis=1)
    first[:, 0] *= region_split.sum()
    # Starting robots are spread by region, then by the work available in each.
    spread = (region_split / region_split.sum())[None, :, None, None] * (
        work / work.sum(axis=3, keepdims=True)
    )
    units_2026 = np.zeros((n, nr, nt, nk))
    units_2026[:, :, :2] = first[:, None, :, None] * spread
    stock = np.zeros((n, nr, nt, nk))
    stock[:, :, :2] = units_2026[:, :, :2] * p["prior_stock_ratio"]
    trial_stock = np.zeros_like(stock)

    built_2026 = np.stack([observed, one(p["mobile_manipulators_2026"])], axis=1)
    cumulative_start = np.stack(
        [
            observed * 1.35,
            np.maximum(p["cumulative_mobile_manipulators"], built_2026[:, 1]),
        ],
        axis=1,
    )
    cumulative = cumulative_start.copy()
    # Average cost in a year reflects output to the middle of it. This year's output
    # is not yet known, so last year's stands in for the first half.
    reference = cumulative_start - built_2026 / 2
    total = built_2026
    unit_cost_2026 = np.stack(
        [one(p["humanoid_cost_2026"]), one(p["mobile_manipulator_cost_2026"])], axis=1
    )
    floor = one(p["cost_floor_share"])[:, None]
    exponent, trend = cost_curve(p, loops)
    learning, trend = one(exponent)[:, None], one(trend)[:, None]
    assembly = one(p["assembly_capacity_2026"])[:, None] * np.array(
        [p[f"assembly_split.{r}"] for r in MAKERS]
    )
    components = np.stack(
        [one(p[f"component_capacity_2026.{c}"]) for c in COMPONENTS], axis=1
    )
    china_components = np.stack(
        [one(p[f"china_component_share.{c}"]) for c in COMPONENTS], axis=1
    )
    # Component plants take two years, so next year's capacity is already settled.
    components_next = components
    funding = np.ones(n)
    progress = np.zeros(n)
    data_hours = data_start = None
    shipments_before = observed
    price_before = None

    f32 = np.float32
    result = Result(
        loops=loops,
        inputs=p,
        humanoid_shipments=np.empty((n, ny), f32),
        other_shipments=np.empty((n, ny), f32),
        industrial_installations=_copy_industrial(register, n),
        v1_units=np.empty((n, ny, nr, nt), f32),
        v1_demand=np.empty((n, ny, nr, nt), f32),
        task_share=np.empty((n, ny, nr, nt, nk), f32),
        paid_hours=np.empty((n, ny, nr, nt), f32),
        mtbi=np.empty((n, ny, nt, nk), f32),
        supervision=np.empty((n, ny, nt, nk), f32),
        cost=np.empty((n, ny, nr, nt, nk), f32),
        payback=np.empty((n, ny, nr, nt, nk), f32),
        production_cost=np.empty((n, ny, 2), f32),
        component_ceiling=np.empty((n, ny, len(COMPONENTS)), f32),
        funding=np.empty((n, ny), f32),
        binding=np.empty((n, ny, nr), np.int8),
        binding_world=np.empty((n, ny), np.int8),
        economic_demand_2026=np.empty(n),
    )

    for y, year in enumerate(YEARS):
        # Capability
        gain = progress.copy()
        if loops.data and y:
            gain += one(p["data_exponent"]) * np.log(data_hours / data_start)
        raw = raw_mtbi_2026 * np.exp(_wide(gain))
        base_ceiling = _wide(p["mtbi_ceiling"])
        if hardware_boost is not None and hardware_boost.mtbi_ceiling_mult is not None:
            base_ceiling = base_ceiling * _wide(hardware_boost.mtbi_ceiling_mult[:, y])
        ceiling = np.maximum(base_ceiling, raw_mtbi_2026)
        # Slows smoothly towards the ceiling and equals the 2026 value at the start.
        mobile_mtbi = 1 / (1 / raw + 1 / ceiling - np.exp(-_wide(gain)) / ceiling)
        mtbi = np.empty((n, 1, nt, nk))
        mtbi[:, :, :2] = mobile_mtbi
        mtbi[:, :, 2] = p["mtbi_fixed_arm"]
        if loops.ai_progress:
            gap = np.exp(-_wide(p["speed_catch_up"]) * y)
        else:
            gap = 1.0
        top, start = _wide(p["relative_speed_limit"]), _wide(p["relative_speed_2026"])
        if hardware_boost is not None and hardware_boost.speed_limit_mult is not None:
            top = top * _wide(hardware_boost.speed_limit_mult[:, y])
        speed = by_type(top - (top - start) * gap, p["fixed_arm_speed"])

        # Production cost and landed price
        if loops.cost or loops.time_trend:
            midyear = cumulative + total / 2 if y else reference
            volume = (midyear / reference) ** -learning * np.exp(-trend * y)
            yr_floor = floor
            if (
                hardware_boost is not None
                and hardware_boost.cost_floor_mult is not None
            ):
                yr_floor = np.maximum(
                    floor * hardware_boost.cost_floor_mult[:, y, None],
                    np.minimum(floor, 0.05),
                )
            unit_cost = unit_cost_2026 * (yr_floor + (1 - yr_floor) * volume)
        else:
            unit_cost = unit_cost_2026
        duty = np.broadcast_to(tariff, (n, *tariff.shape)).copy()
        extra = p["section_232.rate"] * (year >= one(p["section_232_year"]))
        us = REGIONS.index("us")
        imported = np.arange(len(MAKERS)) != us
        duty[:, us, imported] += extra[:, None]
        landed = origin_cost * (1 + duty)
        appeal = preference * landed ** -p["origin_choice_strength"]
        if year > 2026:
            appeal[:, 1, 0] *= 1 - p["import_ban.us"]
            appeal[:, 2, 0] *= 1 - p["import_ban.europe"]
        sourcing = appeal / appeal.sum(axis=2, keepdims=True)
        buyer_factor = (sourcing * landed).sum(axis=2)[:, :nr, None]
        markup = 1 + p["price_markup"]
        price = np.empty((n, nr, nt, 1))
        price[:, :, :2, 0] = unit_cost[:, None, :] * markup * buyer_factor
        price[:, :, 2, 0] = fixed_arm_price[:, :, 0, 0]
        price[:, 1, 2, 0] *= 1 + extra
        price *= subsidy

        # Cost per useful hour and payback
        wage = wage_2026 * (1 + wage_growth) ** y
        yr_avail = _wide(p["availability"])
        if hardware_boost is not None and hardware_boost.availability_mult is not None:
            # The cap must not pull down an input that already exceeds it.
            yr_avail = np.minimum(
                yr_avail * _wide(hardware_boost.availability_mult[:, y]),
                np.maximum(yr_avail, 0.98),
            )
        yr_life = life
        if hardware_boost is not None and hardware_boost.service_life_mult is not None:
            yr_life = life.copy()
            yr_life[:, :, :2] = yr_life[:, :, :2] * _wide(
                hardware_boost.service_life_mult[:, y]
            )
        economics = unit_economics(
            wage=wage,
            price=price,
            integration=integration,
            hours=_wide(p["scheduled_hours"]),
            availability=yr_avail,
            mtbi=mtbi,
            minutes=_wide(p["intervention_minutes"]),
            response=p["response_minutes"],
            half_mtbi=_wide(p["monitoring_half_mtbi"]),
            speed=speed,
            good=_wide(p["good_output_share"]),
            life=yr_life,
            rate=p["discount_rate"],
            maintenance=p["maintenance_share"],
            energy=p["energy_cost"],
            supervisor_factor=p["supervisor_wage_factor"],
        )
        useful = np.broadcast_to(economics["useful"], stock.shape)
        operating = np.broadcast_to(economics["operating"], stock.shape)

        # V1 demand
        before = p["access_before_certification"]
        access = np.ones((n, nr, nt, 1))
        access[:, :, :1] = before + (1 - before) * np.clip(year - certified + 1, 0, 1)
        shares = target_shares(
            economics["payback"],
            economics["cost"],
            feasible * access,
            _wide(p["payback_limit"]),
            p["payback_spread"],
            p["type_choice_strength"],
        )
        target = work * shares / useful
        done = np.minimum(
            1, np.divide(stock, target, out=np.ones_like(stock), where=target > 0)
        )
        pace = np.minimum(
            1, _wide(p["adoption_external"]) + _wide(p["adoption_imitation"]) * done
        )
        retired = stock / yr_life
        demand = pace * np.maximum(0, target - stock) + np.minimum(
            retired, np.maximum(0, target - stock + retired)
        )
        if y == 0:
            result.economic_demand_2026[:] = demand[:, :, 0].sum(axis=(1, 2))
            # 2026 is observed, so it replaces the model's demand for mobile robots.
            paid = _wide(p["paid_share_2026"])
            trials = units_2026 * (1 - paid)
            demand[:, :, :2] = 0
            pilots = units_2026 * paid
            shipped_other = other_uses
            ratio = np.ones((n, nr, 2))
            limit = np.zeros((n, nr), np.int8)
            limit_world = np.zeros(n, np.int8)
            load = (
                built_2026.sum(axis=1)[:, None]
                * assembly
                / assembly.sum(axis=1, keepdims=True)
            )
            component_load = built_2026 @ intensity
            shipments = observed
        else:
            # Pilots go ahead whether or not they pay back, and follow funding.
            trials = units_2026 * (1 - paid) * _wide(funding)
            pilots = units_2026 * paid * _wide(funding)
            growth = one(p["other_use_growth"]) * one(p["other_use_growth_decay"]) ** (
                y - 1
            )
            growth = growth + p["annual_log_sd"] * p["noise"][:, y]
            cheaper = (unit_cost[:, 0] / price_before) ** -one(
                p["other_use_price_elasticity"]
            )
            other_uses = other_uses * np.exp(growth) * cheaper
            wanted_other = other_uses * funding ** p["funding_effect_on_other_uses"]
            v1_wanted = (demand + pilots + trials)[:, :, :2].sum(axis=3)
            # The rest of the world follows the three regions together.
            row_wanted = v1_row_2026 * (v1_wanted[:, :, 0].sum(axis=1) / first[:, 0])
            outside = wanted_other + row_wanted
            orders = np.concatenate([v1_wanted.sum(axis=2), outside[:, None]], axis=1)
            ordered = np.stack(
                [v1_wanted[:, :, 0].sum(axis=1) + outside, v1_wanted[:, :, 1].sum(1)],
                axis=1,
            )
            component_load = ordered @ intensity
            controlled = np.zeros(n, bool)
            if loops.supply_limits:
                usable, controlled = open_to_west(
                    assembly,
                    components,
                    china_components,
                    one(p["component_export_control"])[:, None],
                    component_load,
                    ordered.sum(axis=1, keepdims=True),
                )
                made, load = assemble(orders, sourcing, usable)
                filled = np.divide(
                    made.sum(axis=2), orders, out=np.ones_like(orders), where=orders > 0
                )
            else:
                filled = np.ones_like(orders)
                load = (orders[:, :, None] * sourcing).sum(axis=1)
            built = np.stack(
                [
                    (v1_wanted[:, :, 0] * filled[:, :nr]).sum(axis=1)
                    + outside * filled[:, nr],
                    (v1_wanted[:, :, 1] * filled[:, :nr]).sum(axis=1),
                ],
                axis=1,
            )
            use = built @ intensity
            if loops.supply_limits:
                cover = np.minimum(
                    1,
                    np.divide(components, use, out=np.ones_like(use), where=use > 0),
                )
            else:
                cover = np.ones_like(use)
            # A type is held back by the scarcest component it uses.
            allowed = np.stack(
                [
                    np.where(intensity[t] > 0, cover, 1).min(axis=1)
                    for t in range(len(MOBILE))
                ],
                axis=1,
            )
            ratio = filled[:, :nr, None] * allowed[:, None, :]
            shipped_other = wanted_other * filled[:, nr] * allowed[:, 0]
            total = built * allowed
            shipments = total[:, 0]
            tight = 2 + np.where(intensity[0] > 0, cover, 1).argmin(axis=1)
            scarce = allowed[:, 0] < 0.999
            west = np.arange(nr) != REGIONS.index("china")
            factories = np.where(controlled, LIMITS.index("export_controls"), 1)
            factories_region = np.where(
                controlled[:, None] & west, LIMITS.index("export_controls"), 1
            )
            limit = np.where(
                scarce[:, None],
                tight[:, None],
                np.where(filled[:, :nr] < 0.999, factories_region, 0),
            )
            short = built[:, 0] < 0.999 * ordered[:, 0]
            limit_world = np.where(scarce, tight, np.where(short, factories, 0))

        delivered, trial_units = demand + pilots, trials.copy()
        delivered[:, :, :2] *= ratio[..., None]
        trial_units[:, :, :2] *= ratio[..., None]
        # Robots beyond the target retire without being replaced.
        stock_end = stock - retired + delivered
        trial_stock = trial_stock * (1 - 1 / yr_life) + trial_units

        # Robots work half of the year in which they arrive or retire.
        working = (stock + stock_end) / 2
        helped = np.minimum(1, _wide(p["intervention_minutes"]) / 60 / mtbi)
        yearly = working * operating * WEEKS / 1000  # million hours
        trial_hours = trial_stock * operating * WEEKS / 1000
        learned = (yearly + trial_hours)[:, :, :2].sum(axis=(1, 2, 3))
        learned = learned + (
            p["other_use_data_weight"] * shipped_other * OTHER_USE_HOURS / 1000
        )
        if y == 0:
            data_start = data_hours = learned
        else:
            data_hours = data_hours + learned

        r = result
        r.humanoid_shipments[:, y] = shipments
        r.other_shipments[:, y] = shipped_other
        r.v1_units[:, y] = (delivered + trial_units).sum(axis=3)
        r.v1_demand[:, y] = (demand + pilots + trials).sum(axis=3)
        r.task_share[:, y] = np.minimum(1, working * useful / work)
        r.paid_hours[:, y] = (yearly * (1 - helped)).sum(axis=3)
        r.mtbi[:, y] = mtbi[:, 0]
        r.supervision[:, y] = economics["supervision"][:, 0]
        r.cost[:, y] = economics["cost"]
        r.payback[:, y] = economics["payback"]
        r.production_cost[:, y] = unit_cost
        r.component_ceiling[:, y] = components
        r.funding[:, y] = funding
        r.binding[:, y] = limit
        r.binding_world[:, y] = limit_world

        # State for next year
        stock = stock_end
        price_before = unit_cost[:, 0]
        if y:
            cumulative = cumulative + total + p["learning_spillover"] * total[:, ::-1]
        headroom = p["capacity_headroom"]
        if y == 0:
            load_before = load / p["planning_trend_cap"]
            component_before = component_load / p["planning_trend_cap"]
        assembly = _expand(
            assembly,
            load,
            load_before,
            one(p["assembly_growth_limit"])[:, None],
            funding[:, None],
            headroom,
            p["planning_trend_cap"],
            1,
        )
        plans = (
            component_load,
            component_before,
            one(p["component_growth_limit"])[:, None],
            funding[:, None],
            headroom,
            p["planning_trend_cap"],
            2,
        )
        if y == 0:
            # Plants for 2027 were begun in response to growth up to 2026.
            components_next = _expand(components, *plans)
        components, components_next = components_next, _expand(components_next, *plans)
        load_before, component_before = load, component_load
        if loops.ai_progress:
            progress = progress + np.log(one(p["mtbi_annual_growth"])) * (
                funding ** p["funding_effect_on_ai"]
            )
        log_funding = p["funding_persistence"] * np.log(funding)
        if loops.capital == "loop" and y:
            surprise = np.log(shipments / shipments_before) - one(p["expected_growth"])
            log_funding = log_funding + one(p["funding_response"]) * surprise
        elif loops.capital == "random":
            log_funding = log_funding - p["slump_size"] * (p["slump_year"] == year + 1)
        funding = np.exp(np.clip(log_funding, math.log(0.2), math.log(3)))
        shipments_before = shipments
    return result


def _copy_industrial(register: dict[str, Any], n: int) -> np.ndarray:
    """The causal model does not explain IFR installations, so it copies them."""
    r = copy.copy(register)
    r["samples"] = n
    return np.stack(list(baseline.run(r)["industrial"].values()), axis=1)


def regime(register: dict[str, Any], name: str | None) -> dict[str, Any]:
    """Input overrides for a named policy regime."""
    if name is None:
        return {}
    regimes = values(register, "policy_regimes")
    if name not in regimes:
        raise ValueError(f"unknown policy regime {name}; choose from {sorted(regimes)}")
    return regimes[name]


def check(register: dict[str, Any], n: int = 100) -> None:
    """Raise ValueError if either model cannot run on the register.

    A short run also exercises the baseline, which supplies the industrial series.
    """
    for name in (None, *register.get("policy_regimes", {})):
        label = f"policy regime {name}" if name else "default run"
        try:
            result = simulate(register, n=n, overrides=regime(register, name))
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(
                f"{label}: the models cannot use these inputs "
                f"({type(error).__name__}: {error})"
            ) from error
        for series in (result.humanoid_shipments, result.industrial_installations):
            if not np.isfinite(series).all():
                raise ValueError(f"{label}: shipments are not finite")


def without(loops: Loops, names: list[str]) -> Loops:
    """Switch off the named loops."""
    off = {"data": False, "cost": False, "capital": "off"}
    return replace(loops, **{name: off[name] for name in names})
