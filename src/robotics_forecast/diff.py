"""Compare simulation quantiles between two assumptions files."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np

from . import baseline

Paths = dict[int, np.ndarray]
ModelRunner = Callable[[dict[str, Any]], dict[str, Paths]]

MODELS: dict[str, ModelRunner] = {
    "baseline": baseline.run,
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
    entries: dict[str, Any] = {}
    for group, section in register.items():
        if not isinstance(section, dict):
            continue
        for name, entry in section.items():
            entries[f"{group}.{name}"] = entry
    return entries


def changed_inputs(
    base_register: dict[str, Any], head_register: dict[str, Any]
) -> list[str]:
    """Return sorted ``group.name`` keys that differ between two registers."""
    base = _flatten_entries(base_register)
    head = _flatten_entries(head_register)
    keys = sorted(set(base) | set(head))
    return [k for k in keys if base.get(k) != head.get(k)]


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
    for series in sorted(set(base_out) | set(head_out)):
        base_series = base_out.get(series, {})
        head_series = head_out.get(series, {})
        for year in sorted(set(base_series) | set(head_series)):
            if year in base_series:
                bp10, bp50, bp90 = (
                    float(x) for x in np.percentile(base_series[year], [10, 50, 90])
                )
            else:
                bp10 = bp50 = bp90 = float("nan")
            if year in head_series:
                hp10, hp50, hp90 = (
                    float(x) for x in np.percentile(head_series[year], [10, 50, 90])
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


def _format_delta(base: float, head: float) -> str:
    if np.isnan(base) or np.isnan(head):
        return f"{base:.1f} -> {head:.1f}"
    delta = head - base
    if delta == 0:
        return "0.0 (0.0%)"
    if base != 0:
        pct = delta / base * 100
        return f"{delta:+.1f} ({pct:+.1f}%)"
    return f"{delta:+.1f}"


def _format_cell_md(base: float, head: float) -> str:
    if np.isnan(base) or np.isnan(head):
        return f"{base:.1f} → {head:.1f}"
    delta = head - base
    if delta == 0:
        return f"{base:.1f} → {head:.1f} (Δ 0.0)"
    if base != 0:
        pct = delta / base * 100
        return f"{base:.1f} → {head:.1f} (Δ {delta:+.1f}, {pct:+.1f}%)"
    return f"{base:.1f} → {head:.1f} (Δ {delta:+.1f})"


def format_text(
    diffs: list[QuantileDiff],
    changed: list[str] | None = None,
    model: str = "baseline",
) -> str:
    """Format quantile diffs as an aligned plain-text table."""
    lines = [f"Assumption impact report ({model})"]
    if changed is not None:
        if changed:
            lines.append("Changed inputs: " + ", ".join(changed))
        else:
            lines.append("Changed inputs: none")
    lines.append(f"{'series':<12}{'year':>6}{'10% Δ':>20}{'50% Δ':>20}{'90% Δ':>20}")
    for d in diffs:
        lines.append(
            f"{d.series:<12}{d.year:>6}"
            f"{_format_delta(d.base_p10, d.head_p10):>20}"
            f"{_format_delta(d.base_p50, d.head_p50):>20}"
            f"{_format_delta(d.base_p90, d.head_p90):>20}"
        )
    return "\n".join(lines)


def format_markdown(
    diffs: list[QuantileDiff],
    changed: list[str] | None = None,
    model: str = "baseline",
) -> str:
    """Format quantile diffs as GitHub-flavored Markdown."""
    lines = [f"## Assumption impact report ({model})", ""]
    if changed is not None:
        if changed:
            items = ", ".join(f"`{k}`" for k in changed)
            lines.append(f"Changed inputs: {items}")
        else:
            lines.append("Changed inputs: none")
        lines.append("")
    lines.append(
        "| Series | Year | 10% (base → head, Δ) "
        "| 50% (base → head, Δ) | 90% (base → head, Δ) |"
    )
    lines.append("|---|---:|---:|---:|---:|")
    for d in diffs:
        lines.append(
            f"| {d.series} | {d.year} "
            f"| {_format_cell_md(d.base_p10, d.head_p10)} "
            f"| {_format_cell_md(d.base_p50, d.head_p50)} "
            f"| {_format_cell_md(d.base_p90, d.head_p90)} |"
        )
    return "\n".join(lines)
