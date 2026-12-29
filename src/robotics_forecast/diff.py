"""Compare simulation quantiles between two assumptions files."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np

from . import analysis, baseline, causal, sdl

Paths = dict[int, np.ndarray]
ModelRunner = Callable[[dict[str, Any]], dict[str, Paths]]


def _run_causal(register: dict[str, Any]) -> dict[str, Paths]:
    """The main causal outputs. Cost, payback and MTBI are for a humanoid on totes."""
    r, mobile = causal.simulate(register), len(causal.MOBILE)
    series = {
        "humanoid (thousands)": r.humanoid_shipments,
        "industrial (thousands)": r.industrial_installations,
        "paid hours (millions)": r.paid_hours[..., :mobile].sum(axis=(2, 3)),
        "MTBI (hours)": r.mtbi[:, :, 0, 0],
        "humanoid production cost (US$)": r.production_cost[:, :, 0],
    }
    for i, region in enumerate(causal.REGIONS):
        units = r.v1_units[:, :, i, :mobile].sum(axis=2)
        series[f"{region} V1 mobile robots (thousands)"] = units
        series[f"{region} cost per useful hour (US$)"] = r.cost[:, :, i, 0, 0]
        series[f"{region} payback (months)"] = r.payback[:, :, i, 0, 0]
    return {
        name: {year: sample[:, y] for y, year in enumerate(causal.YEARS)}
        for name, sample in series.items()
    }


def _run_sdl(register: dict[str, Any]) -> dict[str, Paths]:
    """Main SDL V2 outputs by domain and commercial R&D sector."""
    r = sdl.simulate(register)
    series: dict[str, np.ndarray] = {}
    for d, dom in enumerate(sdl.DOMAINS):
        series[f"{dom} Lab MTBI (hours)"] = r.lab_mtbi[:, :, d]
        series[f"{dom} validated throughput (E1 exp/wk/cell)"] = r.validated_throughput[
            :, :, d
        ]
        series[f"{dom} cost per experiment (US$)"] = r.cost_per_experiment[:, :, d]
        series[f"{dom} leverage (E1 exp/wk/FTE)"] = r.leverage[:, :, d]
    for s, sec in enumerate(sdl.SECTORS):
        series[f"{sec} installed SDL cells"] = r.installed_cells[:, :, s]
    return {
        name: {year: sample[:, y] for y, year in enumerate(sdl.YEARS)}
        for name, sample in series.items()
    }


MODELS: dict[str, ModelRunner] = {
    "baseline": baseline.run,
    "causal": _run_causal,
    "sdl": _run_sdl,
}


@dataclass(frozen=True)
class QuantileDiff:
    """10th, 50th and 90th percentile comparison for one series and year."""

    series: str
    year: int
    base_p10: float
    head_p10: float
    base_p50: float
    head_p50: float
    base_p90: float
    head_p90: float


def _flatten_entries(register: dict[str, Any]) -> dict[str, Any]:
    """Map ``group.name`` to each entry, and settings such as ``seed`` to values."""
    entries: dict[str, Any] = {}
    for group, section in register.items():
        if isinstance(section, dict):
            entries.update({f"{group}.{name}": e for name, e in section.items()})
        else:
            entries[group] = {"value": section}
    return entries


def _spec(entry: dict[str, Any] | None) -> Any:
    """The part of an entry that the models read.

    Older files leave out a distribution's type. The parameter names identify it,
    so adding the type is not a change.
    """
    if entry is None:
        return None
    if "distribution" in entry:
        return {k: v for k, v in entry["distribution"].items() if k != "type"}
    return entry["value"]


def changed_inputs(
    base_register: dict[str, Any], head_register: dict[str, Any]
) -> list[str]:
    """Return sorted names of inputs added, removed or given a new value."""
    base = _flatten_entries(base_register)
    head = _flatten_entries(head_register)
    keys = sorted(set(base) | set(head))
    return [k for k in keys if _spec(base.get(k)) != _spec(head.get(k))]


def changed_notes(
    base_register: dict[str, Any], head_register: dict[str, Any]
) -> list[str]:
    """Return inputs whose status, source or other notes changed, but not the value."""
    base = _flatten_entries(base_register)
    head = _flatten_entries(head_register)
    moved = changed_inputs(base_register, head_register)
    keys = sorted(set(base) & set(head))
    return [k for k in keys if base[k] != head[k] and k not in moved]


def compare(
    base_register: dict[str, Any],
    head_register: dict[str, Any],
    *,
    model: str = "baseline",
) -> list[QuantileDiff]:
    """Run ``model`` on both registers and return quantile diffs per series/year."""
    if model not in MODELS:
        raise ValueError(f"unknown model {model!r}; expected one of {sorted(MODELS)}")
    runner = MODELS[model]
    base_out = runner(base_register)
    head_out = runner(head_register)
    diffs: list[QuantileDiff] = []
    for series in dict.fromkeys([*base_out, *head_out]):
        base_series = base_out.get(series, {})
        head_series = head_out.get(series, {})
        for year in sorted(set(base_series) | set(head_series)):
            if year in base_series:
                bp10, bp50, bp90 = (
                    float(x) for x in analysis.quantiles(base_series[year])
                )
            else:
                bp10 = bp50 = bp90 = float("nan")
            if year in head_series:
                hp10, hp50, hp90 = (
                    float(x) for x in analysis.quantiles(head_series[year])
                )
            else:
                hp10 = hp50 = hp90 = float("nan")
            diffs.append(
                QuantileDiff(
                    series=series,
                    year=year,
                    base_p10=bp10,
                    head_p10=hp10,
                    base_p50=bp50,
                    head_p50=hp50,
                    base_p90=bp90,
                    head_p90=hp90,
                )
            )
    return diffs


def _number(value: float) -> str:
    if np.isnan(value):
        return "none"
    if np.isinf(value):
        return "never"
    return f"{value:.1f}" if abs(value) >= 10 else f"{value:.2f}"


def _format_delta(base: float, head: float) -> str:
    """The change, or both values where a difference has no meaning."""
    if base == head:
        return "0.0"
    if not (np.isfinite(base) and np.isfinite(head)):
        return f"{_number(base)} → {_number(head)}"
    delta = head - base
    sign = "+" if delta > 0 else ""
    text = sign + _number(delta)
    return f"{text} ({delta / base:+.1%})" if base else text


def _format_cell_md(base: float, head: float) -> str:
    cell = f"{_number(base)} → {_number(head)}"
    if base != head and not (np.isfinite(base) and np.isfinite(head)):
        return cell
    return f"{cell} (Δ {_format_delta(base, head)})"


def _split(diffs: list[QuantileDiff]) -> tuple[list[QuantileDiff], list[str]]:
    """Separate the rows of series that moved from the names of those that did not."""
    moved = {
        d.series
        for d in diffs
        if (d.base_p10, d.base_p50, d.base_p90) != (d.head_p10, d.head_p50, d.head_p90)
    }
    same = dict.fromkeys(d.series for d in diffs if d.series not in moved)
    return [d for d in diffs if d.series in moved], list(same)


def format_text(
    diffs: list[QuantileDiff],
    changed: list[str] | None = None,
    model: str = "baseline",
    notes: list[str] | None = None,
) -> str:
    """Format quantile diffs as an aligned plain-text table."""
    lines = [f"Assumption impact report ({model})"]
    if changed is not None:
        lines.append("Changed inputs: " + (", ".join(changed) or "none"))
    if notes:
        lines.append("Changed notes only: " + ", ".join(notes))
    rows, same = _split(diffs)
    if same:
        lines.append("No effect on: " + ", ".join(same))
    if rows:
        width = max(12, *(len(d.series) + 1 for d in rows))
        lines.append(
            f"{'series':<{width}}{'year':>6}{'10% Δ':>22}{'50% Δ':>22}{'90% Δ':>22}"
        )
    for d in rows:
        lines.append(
            f"{d.series:<{width}}{d.year:>6}"
            f"{_format_delta(d.base_p10, d.head_p10):>22}"
            f"{_format_delta(d.base_p50, d.head_p50):>22}"
            f"{_format_delta(d.base_p90, d.head_p90):>22}"
        )
    return "\n".join(lines)


def format_markdown(
    diffs: list[QuantileDiff],
    changed: list[str] | None = None,
    model: str = "baseline",
    notes: list[str] | None = None,
) -> str:
    """Format quantile diffs as GitHub-flavoured Markdown."""
    lines = [f"## Assumption impact report ({model})", ""]
    if changed is not None:
        names = ", ".join(f"`{k}`" for k in changed) or "none"
        lines += [f"Changed inputs: {names}", ""]
    if notes:
        names = ", ".join(f"`{k}`" for k in notes)
        lines += [f"Changed notes only: {names}", ""]
    rows, same = _split(diffs)
    if same:
        lines += ["No effect on: " + ", ".join(same), ""]
    if rows:
        lines += [
            "| Series | Year | 10% (base → head, Δ) "
            "| 50% (base → head, Δ) | 90% (base → head, Δ) |",
            "|---|---:|---:|---:|---:|",
        ]
    for d in rows:
        lines.append(
            f"| {d.series} | {d.year} "
            f"| {_format_cell_md(d.base_p10, d.head_p10)} "
            f"| {_format_cell_md(d.base_p50, d.head_p50)} "
            f"| {_format_cell_md(d.base_p90, d.head_p90)} |"
        )
    return "\n".join(lines)
