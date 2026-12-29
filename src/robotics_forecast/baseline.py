"""Trend-line baseline: the simple forecast a causal model has to beat."""

from typing import Any

import numpy as np

from .assumptions import values

Paths = dict[int, np.ndarray]


def humanoid(register: dict[str, Any], rng: np.random.Generator) -> Paths:
    """Simulate annual humanoid shipments, in thousands."""
    a, n = values(register, "humanoid"), register["samples"]
    q4, slump = a["shipped_q4_2026"], a["slump"]
    level = a["shipped_jan_sep_2026"] + rng.triangular(
        q4["low"], q4["mode"], q4["high"], n
    )
    persistent = rng.normal(0, a["persistent_log_sd"], n)
    slump_year = rng.integers(slump["first_year"], slump["last_year"] + 1, n)
    has_slump = rng.random(n) < slump["probability"]
    paths = {2026: level}
    for year, median in sorted(a["median_growth"].items()):
        growth = np.log(median) + persistent + rng.normal(0, a["annual_log_sd"], n)
        growth = growth - slump["log_drop"] * (has_slump & (slump_year == year))
        level = level * np.exp(growth)
        paths[year] = level
    return paths


def industrial(
    register: dict[str, Any], rng: np.random.Generator, end: int = 2035
) -> Paths:
    """Simulate annual industrial robot installations, in thousands."""
    a, n = values(register, "industrial"), register["samples"]
    first, later = a["growth_2026"], a["growth_after_2026"]
    level = a["installed_2025"] * np.exp(
        rng.normal(np.log(first["median"]), first["log_sd"], n)
    )
    persistent = rng.normal(0, later["persistent_log_sd"], n)
    paths = {2026: level}
    for year in range(2027, end + 1):
        growth = (
            np.log(later["median"]) + persistent + rng.normal(0, later["log_sd"], n)
        )
        level = level * np.exp(growth)
        paths[year] = level
    return paths


def run(register: dict[str, Any]) -> dict[str, Paths]:
    """Run both baselines from the register's seed."""
    streams = np.random.default_rng(register["seed"]).spawn(2)
    return {
        "humanoid": humanoid(register, streams[0]),
        "industrial": industrial(register, streams[1]),
    }
