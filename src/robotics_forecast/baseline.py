"""Trend-line baseline: the simple forecast a causal model has to beat."""

import hashlib
from typing import Any

import numpy as np

from .assumptions import sample_distribution, values

Paths = dict[int, np.ndarray]


def _stream(seed: int, *keys: object) -> np.random.Generator:
    """Derive a deterministic RNG stream isolated to a single named draw."""
    payload = "|".join([str(seed), *(str(k) for k in keys)]).encode("utf-8")
    digest = hashlib.blake2b(payload, digest_size=16).digest()
    return np.random.default_rng(int.from_bytes(digest, "little"))


def _base_seed(register: dict[str, Any], rng: np.random.Generator | int | None) -> int:
    if rng is None:
        return int(register["seed"])
    if isinstance(rng, int) and not isinstance(rng, bool):
        return rng
    if isinstance(rng, np.random.Generator):
        return int(rng.integers(0, 2**63))
    raise TypeError(f"unsupported rng argument: {type(rng).__name__}")


def _sample_spec(
    spec: dict[str, Any],
    legacy_type: str,
    rng: np.random.Generator,
    size: int,
) -> np.ndarray:
    """Sample a distribution spec, falling back to legacy untyped dicts."""
    if "type" in spec:
        return sample_distribution(spec, rng, size)
    return sample_distribution({"type": legacy_type, **spec}, rng, size)


def humanoid(
    register: dict[str, Any], rng: np.random.Generator | int | None = None
) -> Paths:
    """Simulate annual humanoid shipments, in thousands."""
    a, n = values(register, "humanoid"), register["samples"]
    seed = _base_seed(register, rng)
    q4, slump = a["shipped_q4_2026"], a["slump"]
    level = a["shipped_jan_sep_2026"] + _sample_spec(
        q4, "triangular", _stream(seed, "humanoid", "shipped_q4_2026"), n
    )
    persistent = (
        _stream(seed, "humanoid", "persistent_log_sd").standard_normal(n)
        * a["persistent_log_sd"]
    )
    slump_year = _stream(seed, "humanoid", "slump_year").integers(
        slump["first_year"], slump["last_year"] + 1, n
    )
    has_slump = _stream(seed, "humanoid", "slump_prob").random(n) < slump["probability"]
    paths = {2026: level}
    for year, median in sorted(a["median_growth"].items()):
        shock = (
            _stream(seed, "humanoid", "annual_log_sd", year).standard_normal(n)
            * a["annual_log_sd"]
        )
        growth = np.log(median) + persistent + shock
        growth = growth - slump["log_drop"] * (has_slump & (slump_year == year))
        level = level * np.exp(growth)
        paths[year] = level
    return paths


def industrial(
    register: dict[str, Any],
    rng: np.random.Generator | int | None = None,
    end: int = 2035,
) -> Paths:
    """Simulate annual industrial robot installations, in thousands."""
    a, n = values(register, "industrial"), register["samples"]
    seed = _base_seed(register, rng)
    first, later = a["growth_2026"], a["growth_after_2026"]
    level = a["installed_2025"] * _sample_spec(
        first, "lognormal", _stream(seed, "industrial", "growth_2026"), n
    )
    persistent = (
        _stream(seed, "industrial", "persistent_log_sd").standard_normal(n)
        * later["persistent_log_sd"]
    )
    paths = {2026: level}
    for year in range(2027, end + 1):
        shock = (
            _stream(seed, "industrial", "annual_log_sd", year).standard_normal(n)
            * later["log_sd"]
        )
        growth = np.log(later["median"]) + persistent + shock
        level = level * np.exp(growth)
        paths[year] = level
    return paths


def run(register: dict[str, Any]) -> dict[str, Paths]:
    """Run both baselines from the register's seed with isolated named streams."""
    seed = int(register["seed"])
    return {
        "humanoid": humanoid(register, seed),
        "industrial": industrial(register, seed),
    }
