"""Self-driving laboratory (SDL) causal submodel, V2 autonomous science track.

Models the four-stage closed scientific loop (plan -> prepare -> characterise ->
update), shifting downstream bottlenecks (reagents, reproducibility, regulation),
commercial R&D adoption driven by discovery ROI, the V1 best-case gate test, and
optional lagged recursive hardware feedback into the V1 robotics model.
"""

import csv
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from . import analysis, causal
from .assumptions import values

YEARS = causal.YEARS
DOMAINS = ("materials", "chemistry", "batteries", "biology")
SECTORS = ("pharma", "batteries_materials", "specialty_chemicals", "national_labs")
SECTOR_DOMAIN = {
    "pharma": "biology",
    "batteries_materials": "batteries",
    "specialty_chemicals": "chemistry",
    "national_labs": "materials",
}
STAGES = ("plan", "prepare", "characterise", "update")
BOTTLENECKS = (*STAGES, "reagents", "reproducibility", "regulation")
MTBI_REGIMES = (
    ("hours", 0.0, 8.0),
    ("overnight", 8.0, 24.0),
    ("weekend", 24.0, 168.0),
    ("multi_week", 168.0, math.inf),
)
WEEKLY_HOURS = 168.0
WEEKS = causal.WEEKS
H95_FACTOR = causal.H95_FACTOR

# Default optimistic best-case shock used by the issue #6 / #24 gate test.
GATE_START_YEAR = 2030
GATE_SHOCK = {
    "availability_mult": 1.10,  # e.g. 0.90 -> 0.98 (clipped in causal.py)
    "cost_floor_mult": 0.70,  # 30% lower BOM cost floor
    "speed_limit_mult": 1.25,  # 25% faster actuators / lighter structure
    "mtbi_ceiling_mult": 1.50,  # 50% higher reliability ceiling
    "service_life_mult": 1.25,  # 25% longer mobile robot service life
}


def draw(
    register: dict[str, Any], n: int, overrides: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Draw every SDL input using deterministic crc32-keyed streams."""
    specs = values(register, "sdl")
    unknown = set(overrides or {}) - set(specs)
    if unknown:
        raise ValueError(f"unknown sdl inputs: {sorted(unknown)}")
    specs.update(overrides or {})
    out: dict[str, Any] = {}
    for name, spec in specs.items():
        causal._draw(f"sdl.{name}", spec, register["seed"], n, out)
    # Strip the temporary "sdl." prefix added purely for stream separation.
    return {k.removeprefix("sdl."): v for k, v in out.items()}


def _domain_array(inputs: dict[str, Any], name: str, n: int) -> np.ndarray:
    cols = [np.broadcast_to(inputs[f"{name}.{d}"], (n,)) for d in DOMAINS]
    return np.stack(cols, axis=1).astype(float)


def _sector_array(inputs: dict[str, Any], name: str, n: int) -> np.ndarray:
    cols = [np.broadcast_to(inputs[f"{name}.{s}"], (n,)) for s in SECTORS]
    return np.stack(cols, axis=1).astype(float)


def _stage_matrix(inputs: dict[str, Any], name: str, n: int) -> np.ndarray:
    rows = []
    for d in DOMAINS:
        cols = [np.broadcast_to(inputs[f"{name}.{d}.{s}"], (n,)) for s in STAGES]
        rows.append(np.stack(cols, axis=1))
    return np.stack(rows, axis=1).astype(float)


@dataclass
class SDLResult:
    """Simulated V2 SDL outputs. Second axis is always the calendar year."""

    inputs: dict[str, Any]
    lab_mtbi: np.ndarray  # (n, ny, nd) operating hours
    unattended_horizon: np.ndarray  # (n, ny, nd) H95 hours
    uptime: np.ndarray  # (n, ny, nd) share 0..1
    stage_capacity: np.ndarray  # (n, ny, nd, 4) exp/week/cell
    loop_hours: np.ndarray  # (n, ny, nd, 4) hours per stage
    raw_throughput: np.ndarray  # (n, ny, nd) exp/week/cell
    validated_throughput: np.ndarray  # (n, ny, nd) E1 exp/week/cell
    cost_per_experiment: np.ndarray  # (n, ny, nd) 2026 US$/E1 exp
    leverage: np.ndarray  # (n, ny, nd) E1 exp/week/FTE
    binding: np.ndarray  # (n, ny, nd) int8 index into BOTTLENECKS
    installed_cells: np.ndarray  # (n, ny, ns) cells worldwide by sector
    cumulative_validated_exps: np.ndarray  # (n, ny, nd) cumulative E1 exps


def simulate(
    register: dict[str, Any],
    n: int | None = None,
    overrides: dict[str, Any] | None = None,
    inputs: dict[str, Any] | None = None,
) -> SDLResult:
    """Run the four-stage closed-loop SDL causal submodel for 2026-2035."""
    n = n or register["causal_samples"]
    p = inputs if inputs is not None else draw(register, n, overrides)
    ny, nd, ns, nst = len(YEARS), len(DOMAINS), len(SECTORS), len(STAGES)

    def one(key: str) -> np.ndarray:
        return np.broadcast_to(np.asarray(p[key], dtype=float), (n,))

    mtbi_2026 = one("lab_mtbi_2026")
    mtbi_growth = one("lab_mtbi_annual_growth")
    mtbi_ceiling = np.maximum(one("lab_mtbi_ceiling"), mtbi_2026)
    data_exp = one("lab_data_exponent")
    avail = one("availability")
    int_min = one("intervention_minutes")
    resp_min = one("response_minutes")
    touches_2026 = one("planned_touches_per_day_2026")
    touches_decay = one("planned_touches_decay")
    restock_min = one("restock_minutes")

    stage_2026 = _stage_matrix(p, "stage_throughput_2026", n)  # (n, nd, 4)
    stage_ceil = np.maximum(_stage_matrix(p, "stage_ceiling", n), stage_2026)
    stage_growth = np.stack(
        [np.broadcast_to(p[f"stage_annual_growth.{s}"], (n,)) for s in STAGES], axis=1
    ).astype(float)  # (n, 4)
    loop_2026 = _stage_matrix(p, "stage_loop_hours_2026", n)  # (n, nd, 4)

    reag_2026 = _domain_array(p, "reagent_ceiling_2026", n)
    reag_growth = one("reagent_ceiling_growth")[:, None]
    reg_ceil = _domain_array(p, "regulation_ceiling", n)
    survival = np.clip(_domain_array(p, "survival_rate", n), 0.05, 0.999)
    # Reproducibility capacity puts false-positive rework on the same weekly scale.
    min_stage_2026 = stage_2026.min(axis=-1)
    repro_cap = (survival / np.maximum(1.0 - survival, 1e-6)) * min_stage_2026 * 1.2

    hourly_cost = one("researcher_hourly_cost")[:, None]
    fte_2026 = one("fte_per_cell_2026")[:, None]
    fte_floor = one("fte_floor_per_cell")[:, None]
    capex = one("cell_capex_2026")[:, None]
    life = one("cell_life_years")[:, None]
    maint = one("maintenance_share")[:, None]
    rate = one("discount_rate")[:, None]
    annuity = rate / (1.0 - (1.0 + rate) ** -life)
    weekly_fixed = (capex * (annuity + maint) / WEEKS) + one("facility_weekly_cost")[
        :, None
    ]
    reag_cost = _domain_array(p, "reagent_cost_per_experiment", n)
    accel = one("acceleration_factor")[:, None]
    disc_val = _sector_array(p, "discovery_value_per_validated_exp", n)
    addressable = _sector_array(p, "addressable_sdl_cells", n)
    cells = _sector_array(p, "installed_sdl_cells_2026", n).copy()
    ext_rate = one("sdl_adoption_external")[:, None]
    imit_rate = one("sdl_adoption_imitation")[:, None]
    roi_thr = one("sdl_roi_threshold")[:, None]
    roi_spread = one("sdl_roi_spread")[:, None]

    domain_of_sector = [DOMAINS.index(SECTOR_DOMAIN[s]) for s in SECTORS]
    f32 = np.float32
    result = SDLResult(
        inputs=p,
        lab_mtbi=np.empty((n, ny, nd), f32),
        unattended_horizon=np.empty((n, ny, nd), f32),
        uptime=np.empty((n, ny, nd), f32),
        stage_capacity=np.empty((n, ny, nd, nst), f32),
        loop_hours=np.empty((n, ny, nd, nst), f32),
        raw_throughput=np.empty((n, ny, nd), f32),
        validated_throughput=np.empty((n, ny, nd), f32),
        cost_per_experiment=np.empty((n, ny, nd), f32),
        leverage=np.empty((n, ny, nd), f32),
        binding=np.empty((n, ny, nd), np.int8),
        installed_cells=np.empty((n, ny, ns), f32),
        cumulative_validated_exps=np.empty((n, ny, nd), f32),
    )

    cum_exps = np.zeros((n, nd), dtype=float)
    cum_start: np.ndarray | None = None
    cells_by_dom = np.zeros((n, nd), dtype=float)

    for y in range(ny):
        # Reliability (Lab MTBI) with diminishing returns towards ceiling
        log_gain = np.log(mtbi_growth) * y
        if y and cum_start is not None:
            ratio = np.maximum(cum_exps / np.maximum(cum_start, 1.0), 1.0)
            log_gain = log_gain[:, None] + data_exp[:, None] * np.log(ratio)
        else:
            log_gain = np.broadcast_to(log_gain[:, None], (n, nd))
        raw_mtbi = mtbi_2026[:, None] * np.exp(log_gain)
        ceil = mtbi_ceiling[:, None]
        mtbi = 1.0 / (1.0 / raw_mtbi + 1.0 / ceil - np.exp(-log_gain) / ceil)
        h95 = mtbi * H95_FACTOR

        # Uptime after unplanned interventions and planned restocking visits
        touches_hr = (touches_2026 * (touches_decay**y)) / 24.0
        downtime_per_op_hr = (int_min + resp_min)[:, None] / 60.0 / mtbi + (
            touches_hr * restock_min / 60.0
        )[:, None]
        uptime = np.clip(avail[:, None] / (1.0 + downtime_per_op_hr), 0.05, 0.98)

        # Stage capacities (smooth saturation toward physical ceilings)
        g_pow = stage_growth[:, None, :] ** y
        raw_s = stage_2026 * g_pow
        s_cap = 1.0 / (
            1.0 / raw_s
            + 1.0 / stage_ceil
            - (1.0 / np.maximum(g_pow, 1e-9)) / stage_ceil
        )
        # Wall-clock loop hours shrink gently with capacity improvements
        speedup = np.maximum(s_cap / np.maximum(stage_2026, 1e-9), 1.0)
        l_hrs = loop_2026 / (speedup**0.35)

        reag_cap = reag_2026 * (reag_growth**y)
        reg_cap_yr = np.broadcast_to(reg_ceil, (n, nd))
        # Physical caps set throughput; all 7 constraints compete for binding status.
        phys_caps = np.concatenate(
            [s_cap, reag_cap[..., None], reg_cap_yr[..., None]], axis=-1
        )
        all_caps = np.concatenate(
            [
                s_cap,
                reag_cap[..., None],
                repro_cap[..., None],
                reg_cap_yr[..., None],
            ],
            axis=-1,
        )
        raw_tput = phys_caps.min(axis=-1) * uptime
        val_tput = raw_tput * survival
        bind_idx = all_caps.argmin(axis=-1).astype(np.int8)

        # FTE staffing falls towards floor as Lab MTBI increases
        mtbi_factor = mtbi_2026[:, None] / np.maximum(mtbi, 1e-6)
        fte = fte_floor + (fte_2026 - fte_floor) * (mtbi_factor**0.5)
        weekly_labour = fte * 40.0 * hourly_cost
        weekly_reagents = raw_tput * reag_cost
        weekly_total = weekly_fixed + weekly_labour + weekly_reagents
        cost_exp = weekly_total / np.maximum(val_tput, 1e-6)
        lev = val_tput / np.maximum(fte, 1e-6)

        # Commercial R&D adoption driven by discovery ROI (Bass model)
        if y > 0:
            sec_tput = val_tput[:, domain_of_sector]
            sec_cost = weekly_total[:, domain_of_sector]
            annual_val = sec_tput * WEEKS * disc_val * accel
            annual_cost = np.maximum(sec_cost * WEEKS, 1.0)
            roi = annual_val / annual_cost
            willing = causal._normal_cdf(
                (np.log(np.maximum(roi, 1e-6)) - np.log(roi_thr)) / roi_spread
            )
            target = addressable * willing
            done = np.minimum(
                1.0, np.divide(cells, target, out=np.ones_like(cells), where=target > 0)
            )
            pace = np.minimum(1.0, ext_rate + imit_rate * done)
            cells = cells + pace * np.maximum(0.0, target - cells)

        # Aggregate installed cells into the 4 domains and accumulate E1 experiments
        cells_by_dom.fill(0.0)
        for s_idx, d_idx in enumerate(domain_of_sector):
            cells_by_dom[:, d_idx] += cells[:, s_idx]
        yr_exps = cells_by_dom * val_tput * WEEKS
        if y == 0:
            cum_start = np.maximum(yr_exps, 1.0)
            cum_exps = yr_exps.copy()
        else:
            cum_exps = cum_exps + yr_exps

        result.lab_mtbi[:, y] = mtbi
        result.unattended_horizon[:, y] = h95
        result.uptime[:, y] = uptime
        result.stage_capacity[:, y] = s_cap
        result.loop_hours[:, y] = l_hrs
        result.raw_throughput[:, y] = raw_tput
        result.validated_throughput[:, y] = val_tput
        result.cost_per_experiment[:, y] = cost_exp
        result.leverage[:, y] = lev
        result.binding[:, y] = bind_idx
        result.installed_cells[:, y] = cells
        result.cumulative_validated_exps[:, y] = cum_exps

    return result


def build_hardware_boost(sdl_result: SDLResult) -> causal.HardwareBoost:
    """Convert cumulative SDL discoveries into lagged V1 hardware multipliers.

    Uses integer-year lab-to-fab delays drawn per run. Discoveries whose lagged
    arrival falls after 2035 contribute zero boost within 2026-2035.
    """
    p = sdl_result.inputs
    cum = sdl_result.cumulative_validated_exps.astype(float)  # (n, ny, nd)
    n, ny, _ = cum.shape
    bat_idx = DOMAINS.index("batteries")
    mat_idx = DOMAINS.index("materials")

    bat_base = np.maximum(cum[:, 0:1, bat_idx], 1.0)
    mat_base = np.maximum(cum[:, 0:1, mat_idx], 1.0)
    bat_log = np.maximum(0.0, np.log(np.maximum(cum[:, :, bat_idx], 1.0) / bat_base))
    mat_log = np.maximum(0.0, np.log(np.maximum(cum[:, :, mat_idx], 1.0) / mat_base))
    comb_log = 0.5 * (bat_log + mat_log)

    delays = np.rint(np.broadcast_to(p["lab_to_fab_delay_years"], (n,))).astype(int)
    delays = np.maximum(delays, 0)

    def lag(arr: np.ndarray) -> np.ndarray:
        out = np.zeros_like(arr)
        row_idx = np.arange(n)
        for y in range(ny):
            src = y - delays
            valid = src >= 0
            if np.any(valid):
                out[row_idx[valid], y] = arr[row_idx[valid], src[valid]]
        return out

    bat_lag = lag(bat_log)
    mat_lag = lag(mat_log)
    comb_lag = lag(comb_log)

    def one(key: str) -> np.ndarray:
        return np.broadcast_to(np.asarray(p[key], dtype=float), (n,))[:, None]

    avail_gain = np.clip(
        bat_lag * one("battery_availability_elasticity"),
        0.0,
        float(p["max_hardware_improvement.availability"]),
    )
    life_gain = np.clip(
        bat_lag * one("battery_life_elasticity"),
        0.0,
        float(p["max_hardware_improvement.service_life"]),
    )
    floor_red = np.clip(
        mat_lag * one("materials_cost_floor_elasticity"),
        0.0,
        float(p["max_hardware_improvement.cost_floor_reduction"]),
    )
    speed_gain = np.clip(
        mat_lag * one("actuator_speed_elasticity"),
        0.0,
        float(p["max_hardware_improvement.speed_limit"]),
    )
    mtbi_gain = np.clip(
        comb_lag * one("hardware_mtbi_ceiling_elasticity"),
        0.0,
        float(p["max_hardware_improvement.mtbi_ceiling"]),
    )

    return causal.HardwareBoost(
        availability_mult=1.0 + avail_gain,
        cost_floor_mult=1.0 - floor_red,
        speed_limit_mult=1.0 + speed_gain,
        mtbi_ceiling_mult=1.0 + mtbi_gain,
        service_life_mult=1.0 + life_gain,
    )


def _compare_v1(base: causal.Result, other: causal.Result) -> dict[str, Any]:
    """Compare two paired V1 runs at 2030 and 2035 with KS distances."""
    y30, y35 = YEARS.index(2030), YEARS.index(2035)
    mobile = len(causal.MOBILE)
    hours_b = base.paid_hours[..., :mobile].sum(axis=(2, 3))
    hours_o = other.paid_hours[..., :mobile].sum(axis=(2, 3))
    metrics = {
        "shipments_2030": (
            base.humanoid_shipments[:, y30],
            other.humanoid_shipments[:, y30],
        ),
        "shipments_2035": (
            base.humanoid_shipments[:, y35],
            other.humanoid_shipments[:, y35],
        ),
        "paid_hours_2030": (hours_b[:, y30], hours_o[:, y30]),
        "paid_hours_2035": (hours_b[:, y35], hours_o[:, y35]),
        "production_cost_2035": (
            base.production_cost[:, y35, 0],
            other.production_cost[:, y35, 0],
        ),
    }
    rows: dict[str, Any] = {}
    max_ks = 0.0
    for name, (a, b) in metrics.items():
        med_a = float(np.median(a))
        med_b = float(np.median(b))
        pct = (med_b / med_a - 1.0) * 100.0 if med_a else 0.0
        ks = analysis.distance(a, b)
        max_ks = max(max_ks, ks)
        rows[name] = {
            "base_p50": med_a,
            "alt_p50": med_b,
            "pct_change": pct,
            "ks_distance": ks,
        }
    return {
        "metrics": rows,
        "max_ks_distance": max_ks,
        "material": max_ks >= analysis.MATERIAL_DISTANCE,
    }


@dataclass
class CoupledResult:
    """Paired V1 + V2 run comparing recursive hardware feedback off vs on."""

    sdl: SDLResult
    v1_off: causal.Result
    v1_on: causal.Result
    feedback_enabled: bool
    comparison: dict[str, Any]


def simulate_coupled(
    register: dict[str, Any],
    *,
    feedback: bool = True,
    n: int | None = None,
    loops: causal.Loops | None = None,
    overrides: dict[str, Any] | None = None,
) -> CoupledResult:
    """Run coupled V1+V2 simulation sharing the same V1 random draws."""
    n = n or register["causal_samples"]
    sdl_res = simulate(register, n=n)
    v1_inputs = causal.draw(register, n, overrides)
    v1_off = causal.simulate(register, loops=loops, n=n, inputs=v1_inputs)
    if feedback:
        boost = build_hardware_boost(sdl_res)
        v1_on = causal.simulate(
            register, loops=loops, n=n, inputs=v1_inputs, hardware_boost=boost
        )
    else:
        v1_on = v1_off
    return CoupledResult(
        sdl=sdl_res,
        v1_off=v1_off,
        v1_on=v1_on,
        feedback_enabled=feedback,
        comparison=_compare_v1(v1_off, v1_on),
    )


def gate_test(
    register: dict[str, Any],
    n: int | None = None,
    start_year: int = GATE_START_YEAR,
) -> dict[str, Any]:
    """Run the Issue #6 / #24 best-case hardware shock gate test on V1."""
    n = n or register["causal_samples"]
    v1_inputs = causal.draw(register, n)
    base = causal.simulate(register, n=n, inputs=v1_inputs)
    ny = len(YEARS)
    mask = np.array([year >= start_year for year in YEARS], dtype=bool)

    def make_mult(val: float) -> np.ndarray:
        arr = np.ones((n, ny), dtype=float)
        arr[:, mask] = val
        return arr

    boost = causal.HardwareBoost(
        availability_mult=make_mult(GATE_SHOCK["availability_mult"]),
        cost_floor_mult=make_mult(GATE_SHOCK["cost_floor_mult"]),
        speed_limit_mult=make_mult(GATE_SHOCK["speed_limit_mult"]),
        mtbi_ceiling_mult=make_mult(GATE_SHOCK["mtbi_ceiling_mult"]),
        service_life_mult=make_mult(GATE_SHOCK["service_life_mult"]),
    )
    shocked = causal.simulate(register, n=n, inputs=v1_inputs, hardware_boost=boost)
    comp = _compare_v1(base, shocked)
    return {
        "start_year": start_year,
        "shock": dict(GATE_SHOCK),
        "threshold_ks": analysis.MATERIAL_DISTANCE,
        **comp,
    }


def binding_shares(binding: np.ndarray) -> np.ndarray:
    """Share of runs in which each bottleneck binds, last axis = BOTTLENECKS."""
    return np.stack(
        [(binding == i).mean(axis=0) for i in range(len(BOTTLENECKS))], axis=-1
    )


def reporting_summary(path: Path | str = "data/sdl_observations.csv") -> dict[str, Any]:
    """Summarise metric reporting shares in data/sdl_observations.csv."""
    csv_path = Path(path)
    with csv_path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    metrics = (
        "lab_mtbi_hours",
        "cost_per_validated_experiment",
        "validated_experiments_per_week_per_researcher",
        "survival_rate",
        "acceleration_factor",
    )
    systems = {r["system"] for r in rows}
    report: dict[str, Any] = {
        "total_rows": len(rows),
        "systems_count": len(systems),
        "not_reported_rows": sum(1 for r in rows if r["value"] == "not_reported"),
        "metrics": {},
    }
    for m in metrics:
        m_rows = [r for r in rows if r["metric"] == m]
        reported = [r for r in m_rows if r["value"] != "not_reported"]
        report["metrics"][m] = {
            "rows": len(m_rows),
            "reported": len(reported),
            "not_reported": len(m_rows) - len(reported),
        }
    return report


def summary(result: SDLResult) -> list[dict[str, Any]]:
    """Flatten SDL simulation quantiles and binding shares into tidy rows."""
    rows: list[dict[str, Any]] = []
    domain_metrics = (
        ("lab_mtbi", "operating hours", result.lab_mtbi),
        ("unattended_horizon_h95", "operating hours", result.unattended_horizon),
        ("uptime", "share", result.uptime),
        ("raw_throughput", "exp/week/cell", result.raw_throughput),
        ("validated_throughput", "E1 exp/week/cell", result.validated_throughput),
        ("cost_per_experiment", "2026 US$/E1 exp", result.cost_per_experiment),
        ("leverage", "E1 exp/week/FTE", result.leverage),
        (
            "cumulative_validated_exps",
            "E1 experiments",
            result.cumulative_validated_exps,
        ),
    )
    for metric, unit, sample in domain_metrics:
        low, mid, high = analysis.quantiles(sample)
        for y, year in enumerate(YEARS):
            for d, dom in enumerate(DOMAINS):
                rows.append(
                    {
                        "metric": metric,
                        "year": year,
                        "domain": dom,
                        "sector": "",
                        "bottleneck": "",
                        "unit": unit,
                        "p10": float(low[y, d]),
                        "p50": float(mid[y, d]),
                        "p90": float(high[y, d]),
                        "share": None,
                    }
                )
    low, mid, high = analysis.quantiles(result.installed_cells)
    for y, year in enumerate(YEARS):
        for s, sec in enumerate(SECTORS):
            rows.append(
                {
                    "metric": "installed_cells",
                    "year": year,
                    "domain": SECTOR_DOMAIN[sec],
                    "sector": sec,
                    "bottleneck": "",
                    "unit": "cells",
                    "p10": float(low[y, s]),
                    "p50": float(mid[y, s]),
                    "p90": float(high[y, s]),
                    "share": None,
                }
            )
    shares = binding_shares(result.binding)
    for y, year in enumerate(YEARS):
        for d, dom in enumerate(DOMAINS):
            for b, name in enumerate(BOTTLENECKS):
                rows.append(
                    {
                        "metric": "binding_bottleneck",
                        "year": year,
                        "domain": dom,
                        "sector": "",
                        "bottleneck": name,
                        "unit": "share of runs",
                        "p10": None,
                        "p50": None,
                        "p90": None,
                        "share": float(shares[y, d, b]),
                    }
                )
    return rows


def check(register: dict[str, Any], n: int = 100) -> None:
    """Validate that the SDL submodel runs and yields finite values."""
    if "sdl" not in register:
        return
    try:
        res = simulate(register, n=n)
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(
            f"sdl: model cannot use these inputs ({type(error).__name__}: {error})"
        ) from error
    for field in (
        res.lab_mtbi,
        res.validated_throughput,
        res.cost_per_experiment,
        res.leverage,
        res.installed_cells,
    ):
        if not np.isfinite(field).all():
            raise ValueError("sdl: simulated outputs are not finite")
