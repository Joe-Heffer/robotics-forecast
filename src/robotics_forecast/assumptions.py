"""Load and validate the assumptions register and observation provenance."""

import csv
import math
import re
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
import yaml

STATUSES = {"measured", "estimated", "guess"}
REGIONS = {"global", "china", "us", "europe", "eu", "rest_of_world"}
FORM_FACTORS = {
    "humanoid",
    "humanoid_legged",
    "humanoid_wheeled",
    "mobile_manipulator",
    "fixed_arm",
    "industrial",
}
DISTRIBUTIONS = {"normal", "lognormal", "triangular", "beta"}
SOURCE_TYPES = {"primary", "secondary"}
OBSERVATION_COLUMNS = (
    "series",
    "period",
    "region",
    "value",
    "unit",
    "status",
    "source_type",
    "retrieved_on",
    "note",
    "source",
)
DEFAULT_STALE_DAYS = 180

REQUIRED_GROUPS = ("humanoid", "industrial")


def _is_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def _is_http_url(value: Any) -> bool:
    return isinstance(value, str) and value.startswith(("https://", "http://"))


def _cites_url(value: Any) -> bool:
    """Accept one URL, or labelled URLs such as ``China: https://... US: https://...``."""
    return isinstance(value, str) and re.search(r"\bhttps?://\S", value) is not None


def _parse_iso_date(value: Any, label: str) -> date:
    if isinstance(value, date) and not isinstance(value, bool):
        # Note: datetime is a subclass of date in Python; reject datetimes.
        if type(value) is date:
            return value
        raise ValueError(f"{label}: must be a YYYY-MM-DD date")
    if not isinstance(value, str):
        raise ValueError(f"{label}: must be a YYYY-MM-DD date")
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{label}: invalid ISO date {value!r}") from exc
    if parsed.isoformat() != value:
        raise ValueError(f"{label}: must be formatted as YYYY-MM-DD")
    return parsed


def validate_distribution(spec: Any, label: str) -> None:
    """Validate a named probability distribution specification."""
    if not isinstance(spec, dict):
        raise ValueError(f"{label}: distribution must be a mapping")
    dist_type = spec.get("type")
    if dist_type not in DISTRIBUTIONS:
        raise ValueError(
            f"{label}: distribution type must be one of {sorted(DISTRIBUTIONS)}"
        )
    keys = set(spec)
    if dist_type == "normal":
        if keys != {"type", "mean", "sd"}:
            raise ValueError(f"{label}: normal distribution requires mean and sd")
        if not _is_number(spec["mean"]) or not _is_number(spec["sd"]):
            raise ValueError(f"{label}: normal parameters must be finite numbers")
        if spec["sd"] < 0:
            raise ValueError(f"{label}: normal sd must be >= 0")
    elif dist_type == "lognormal":
        if keys == {"type", "median", "log_sd"}:
            if not _is_number(spec["median"]) or not _is_number(spec["log_sd"]):
                raise ValueError(
                    f"{label}: lognormal parameters must be finite numbers"
                )
            if spec["median"] <= 0:
                raise ValueError(f"{label}: lognormal median must be > 0")
            if spec["log_sd"] < 0:
                raise ValueError(f"{label}: lognormal log_sd must be >= 0")
        elif keys == {"type", "log_mean", "log_sd"}:
            if not _is_number(spec["log_mean"]) or not _is_number(spec["log_sd"]):
                raise ValueError(
                    f"{label}: lognormal parameters must be finite numbers"
                )
            if spec["log_sd"] < 0:
                raise ValueError(f"{label}: lognormal log_sd must be >= 0")
        else:
            raise ValueError(
                f"{label}: lognormal distribution requires "
                "(median, log_sd) or (log_mean, log_sd)"
            )
    elif dist_type == "triangular":
        if keys != {"type", "low", "mode", "high"}:
            raise ValueError(
                f"{label}: triangular distribution requires low, mode and high"
            )
        low, mode, high = spec["low"], spec["mode"], spec["high"]
        if not all(_is_number(v) for v in (low, mode, high)):
            raise ValueError(f"{label}: triangular parameters must be finite numbers")
        if not (low <= mode <= high):
            raise ValueError(
                f"{label}: triangular parameters must satisfy low <= mode <= high"
            )
    elif dist_type == "beta":
        required = {"type", "alpha", "beta"}
        optional = {"low", "high"}
        if not required.issubset(keys) or not keys.issubset(required | optional):
            raise ValueError(
                f"{label}: beta distribution requires alpha and beta "
                "(and optionally both low and high)"
            )
        if not _is_number(spec["alpha"]) or not _is_number(spec["beta"]):
            raise ValueError(f"{label}: beta parameters must be finite numbers")
        if spec["alpha"] <= 0 or spec["beta"] <= 0:
            raise ValueError(f"{label}: beta alpha and beta must be > 0")
        has_low, has_high = "low" in spec, "high" in spec
        if has_low != has_high:
            raise ValueError(
                f"{label}: beta distribution must specify both low and high or neither"
            )
        if has_low:
            if not _is_number(spec["low"]) or not _is_number(spec["high"]):
                raise ValueError(f"{label}: beta bounds must be finite numbers")
            if not (spec["low"] < spec["high"]):
                raise ValueError(f"{label}: beta bounds must satisfy low < high")


def sample_distribution(
    spec: dict[str, Any], rng: np.random.Generator, size: int
) -> np.ndarray:
    """Draw ``size`` samples from a validated distribution specification."""
    validate_distribution(spec, "distribution")
    dist_type = spec["type"]
    if dist_type == "normal":
        mean, sd = float(spec["mean"]), float(spec["sd"])
        if sd == 0:
            return np.full(size, mean)
        return mean + sd * rng.standard_normal(size)
    if dist_type == "lognormal":
        log_mean = (
            float(np.log(spec["median"]))
            if "median" in spec
            else float(spec["log_mean"])
        )
        log_sd = float(spec["log_sd"])
        return np.exp(log_mean + log_sd * rng.standard_normal(size))
    if dist_type == "triangular":
        low, mode, high = float(spec["low"]), float(spec["mode"]), float(spec["high"])
        if low == high:
            return np.full(size, low)
        return rng.triangular(low, mode, high, size)
    if dist_type == "beta":
        low = float(spec.get("low", 0.0))
        high = float(spec.get("high", 1.0))
        return low + (high - low) * rng.beta(
            float(spec["alpha"]), float(spec["beta"]), size
        )
    raise ValueError(f"unsupported distribution type: {dist_type!r}")


def _validate_data_ref(ref: Any, label: str) -> None:
    if not isinstance(ref, dict):
        raise ValueError(f"{label}: data_ref must be a mapping")
    for field in ("file", "series", "period"):
        val = ref.get(field)
        if not isinstance(val, str) or not val.strip():
            raise ValueError(f"{label}: data_ref.{field} must be a non-empty string")
    if "region" in ref and ref["region"] not in REGIONS:
        raise ValueError(f"{label}: data_ref.region must be one of {sorted(REGIONS)}")
    if "scale" in ref:
        if not _is_number(ref["scale"]) or ref["scale"] <= 0:
            raise ValueError(f"{label}: data_ref.scale must be a positive number")


def load(path: Path | str = "assumptions.yaml") -> dict[str, Any]:
    """Read the register, checking that each input is labelled and explained."""
    register = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(register, dict):
        raise ValueError("assumptions register must be a mapping")
    for name in ("samples", "causal_samples"):
        samples = register.get(name)
        if isinstance(samples, bool) or not isinstance(samples, int) or samples <= 0:
            raise ValueError(f"{name} must be a positive integer")
    for group in REQUIRED_GROUPS:
        if not isinstance(register.get(group), dict):
            raise ValueError(f"{group}: group is missing or not a mapping")
    for group, section in register.items():
        if not isinstance(section, dict):
            continue
        for name, entry in section.items():
            label = f"{group}.{name}"
            if not isinstance(entry, dict):
                raise ValueError(f"{label}: entry must be a mapping")
            has_value = "value" in entry and entry["value"] is not None
            has_dist = "distribution" in entry and entry["distribution"] is not None
            if has_value == has_dist:
                if has_value and has_dist:
                    raise ValueError(
                        f"{label}: entry cannot define both 'value' and 'distribution'"
                    )
                raise ValueError(
                    f"{label}: entry must define either 'value' or 'distribution'"
                )
            if has_dist:
                validate_distribution(entry["distribution"], label)
            status = entry.get("status")
            if status not in STATUSES:
                raise ValueError(f"{label}: status must be one of {sorted(STATUSES)}")
            rationale = entry.get("rationale")
            if not isinstance(rationale, str) or not rationale.strip():
                raise ValueError(f"{label}: rationale is missing")
            source = entry.get("source")
            if status in {"measured", "estimated"}:
                if not _cites_url(source):
                    raise ValueError(f"{label}: {status} inputs need an http(s) source")
            elif source is not None and (not isinstance(source, str) or not source):
                raise ValueError(f"{label}: source must be a non-empty string")
            if "region" in entry and entry["region"] not in REGIONS:
                raise ValueError(f"{label}: region must be one of {sorted(REGIONS)}")
            if "form_factor" in entry and entry["form_factor"] not in FORM_FACTORS:
                raise ValueError(
                    f"{label}: form_factor must be one of {sorted(FORM_FACTORS)}"
                )
            if "last_verified" in entry:
                _parse_iso_date(entry["last_verified"], f"{label}.last_verified")
            if "data_ref" in entry:
                _validate_data_ref(entry["data_ref"], label)
    return register


def values(register: dict[str, Any], group: str) -> dict[str, Any]:
    """Return the bare values or distribution specs for one group of inputs."""
    return {
        name: entry["distribution"] if "distribution" in entry else entry["value"]
        for name, entry in register[group].items()
    }


def filter_entries(
    register: dict[str, Any],
    *,
    group: str | None = None,
    region: str | None = None,
    form_factor: str | None = None,
    status: str | None = None,
) -> dict[str, dict[str, Any]]:
    """Return ``group.name -> entry`` matching all provided metadata filters."""
    result: dict[str, dict[str, Any]] = {}
    for grp, section in register.items():
        if not isinstance(section, dict):
            continue
        if group is not None and grp != group:
            continue
        for name, entry in section.items():
            if region is not None and entry.get("region") != region:
                continue
            if form_factor is not None and entry.get("form_factor") != form_factor:
                continue
            if status is not None and entry.get("status") != status:
                continue
            result[f"{grp}.{name}"] = entry
    return result


def validate_observations(
    path: Path | str = "data/observations.csv",
) -> list[dict[str, str]]:
    """Validate an observations CSV against the epistemic provenance schema."""
    obs_path = Path(path)
    if not obs_path.is_file():
        raise ValueError(f"observations file not found: {obs_path}")
    with obs_path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        fieldnames = reader.fieldnames or []
        missing = [col for col in OBSERVATION_COLUMNS if col not in fieldnames]
        if missing:
            raise ValueError(
                f"{obs_path}: missing required columns: {', '.join(missing)}"
            )
        rows = list(reader)
    for idx, row in enumerate(rows, start=1):
        prefix = f"{obs_path} row {idx}"
        for col in ("series", "period", "unit"):
            if not (row.get(col) or "").strip():
                raise ValueError(f"{prefix}: {col} is required")
        if row.get("region") not in REGIONS:
            raise ValueError(f"{prefix}: region must be one of {sorted(REGIONS)}")
        raw_value = row.get("value", "")
        try:
            num_value = float(raw_value)
        except ValueError as exc:
            raise ValueError(f"{prefix}: value must be numeric") from exc
        if not math.isfinite(num_value) or num_value <= 0:
            raise ValueError(f"{prefix}: value must be finite and > 0")
        if row.get("status") not in STATUSES:
            raise ValueError(f"{prefix}: status must be one of {sorted(STATUSES)}")
        if row.get("source_type") not in SOURCE_TYPES:
            raise ValueError(
                f"{prefix}: source_type must be one of {sorted(SOURCE_TYPES)}"
            )
        _parse_iso_date(row.get("retrieved_on"), f"{prefix}.retrieved_on")
        if not _is_http_url(row.get("source")):
            raise ValueError(f"{prefix}: source must be an http(s) URL")
    return rows


def _read_csv_cached(
    path: Path, cache: dict[Path, list[dict[str, str]]]
) -> list[dict[str, str]]:
    resolved = path.resolve()
    if resolved not in cache:
        if not resolved.is_file():
            raise ValueError(f"referenced data file not found: {path}")
        with resolved.open(encoding="utf-8", newline="") as handle:
            cache[resolved] = list(csv.DictReader(handle))
    return cache[resolved]


def validate(
    assumptions_path: Path | str = "assumptions.yaml",
    observations_path: Path | str | None = None,
    *,
    stale_days: int = DEFAULT_STALE_DAYS,
    today: date | None = None,
) -> list[str]:
    """Validate assumptions, observations, and cross-file references.

    Returns a list of non-fatal warning strings for stale ``measured`` inputs.
    """
    a_path = Path(assumptions_path)
    register = load(a_path)
    base_dir = a_path.parent
    obs_path = (
        Path(observations_path)
        if observations_path is not None
        else base_dir / "data" / "observations.csv"
    )
    validate_observations(obs_path)

    ref_today = today if today is not None else date.today()
    csv_cache: dict[Path, list[dict[str, str]]] = {}
    warnings_list: list[str] = []

    for group, section in register.items():
        if not isinstance(section, dict):
            continue
        for name, entry in section.items():
            label = f"{group}.{name}"
            status = entry["status"]
            if status in {"measured", "estimated"} and "last_verified" not in entry:
                raise ValueError(f"{label}: {status} inputs need a last_verified date")
            if status == "measured":
                verified = _parse_iso_date(
                    entry["last_verified"], f"{label}.last_verified"
                )
                age = (ref_today - verified).days
                if age > stale_days:
                    warnings_list.append(
                        f"{label}: measured input last verified {verified.isoformat()} "
                        f"({age} days ago, threshold {stale_days} days)"
                    )
            if "data_ref" in entry:
                ref = entry["data_ref"]
                ref_file = base_dir / ref["file"]
                rows = _read_csv_cached(ref_file, csv_cache)
                matches = [
                    r
                    for r in rows
                    if r.get("series") == ref["series"]
                    and r.get("period") == ref["period"]
                    and ("region" not in ref or r.get("region") == ref["region"])
                ]
                if not matches:
                    raise ValueError(
                        f"{label}: data_ref ({ref['file']} "
                        f"series={ref['series']} period={ref['period']}) "
                        "matched no rows"
                    )
                if len(matches) > 1:
                    raise ValueError(
                        f"{label}: data_ref ({ref['file']} "
                        f"series={ref['series']} period={ref['period']}) "
                        f"matched {len(matches)} rows; add a region"
                    )
                if "value" in entry and _is_number(entry["value"]):
                    scale = float(ref.get("scale", 1.0))
                    expected = float(matches[0]["value"]) * scale
                    if not math.isclose(float(entry["value"]), expected, rel_tol=1e-6):
                        raise ValueError(
                            f"{label}: value {entry['value']} does not match "
                            f"data_ref value {expected:g}"
                        )
    return warnings_list
