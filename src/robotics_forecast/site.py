"""Build the static site from the repository's data.

Everything except the Assumption Explorer works without JavaScript.
"""

import csv
import hashlib
import json
import math
import re
from concurrent.futures import ThreadPoolExecutor
from html import escape
from pathlib import Path
from typing import Any, NamedTuple

import numpy as np

from . import (
    analysis,
    assumptions,
    baseline,
    calibration,
    causal,
    decision,
    explorer,
    history,
    priorities,
    reliability,
    rivals,
    scenarios,
    scoring,
    sdl,
    translate,
)

REPO = "https://github.com/Joe-Heffer/robotics-forecast"
SITE_URL = "https://joe-heffer.github.io/robotics-forecast/"

# Set the theme before the first paint, so that it does not flash between pages.
THEME_SCRIPT = (
    'document.documentElement.classList.add("js");'
    'try{var t=localStorage.getItem("rf-theme");'
    'if(t==="light"||t==="dark")'
    'document.documentElement.setAttribute("data-theme",t)}catch(e){}'
)


class Page(NamedTuple):
    file: str
    nav: str
    title: str
    summary: str
    sections: tuple[tuple[str, str], ...]

    @property
    def href(self) -> str:
        return "./" if self.file == "index.html" else self.file


PAGES = (
    Page(
        "index.html",
        "Overview",
        "How fast will advanced robots arrive?",
        "Headline forecasts for humanoid and industrial robots.",
        (("forecasts", "Headline forecasts"),),
    ),
    Page(
        "model.html",
        "Model",
        "The causal model",
        "Capability, cost, paid work, bottlenecks and self-driving labs.",
        (
            ("causal", "Causal model"),
            ("bottlenecks", "Bottlenecks and drivers"),
            ("sdl", "Self-driving labs (V2)"),
        ),
    ),
    Page(
        "scenarios.html",
        "Scenarios",
        "Scenarios and policy",
        "Four possible futures, their signposts, and the effect of trade policy.",
        (("scenarios", "Scenarios"), ("policy", "Loops and policy")),
    ),
    Page(
        "explorer.html",
        "Explorer",
        "Assumption Explorer",
        "Change an input and run the model again in your browser.",
        (("explore", "Explorer"),),
    ),
    Page(
        "track-record.html",
        "Track record",
        "Track record",
        "Dated predictions, and tests of past forecasts.",
        (("predictions", "Predictions"), ("backtest", "Backtest")),
    ),
    Page(
        "inputs.html",
        "Inputs and method",
        "Inputs and method",
        "Every assumption and dataset, the model’s known faults and the documents.",
        (("inputs", "Assumptions and data"), ("method", "Method and limits")),
    ),
)

# Chart geometry (wide & compact variants)
W, H, LEFT, RIGHT, TOP, BOTTOM = 720, 320, 66, 22, 18, 34
WC, HC, LEFTC, RIGHTC, TOPC, BOTTOMC = 540, 270, 58, 18, 18, 32

URL_RE = re.compile(r"(https?://\S+)")

MODEL_LABELS = {
    rivals.TREND: "Trend line",
    rivals.SUPPLY: "Cost and supply",
    rivals.FULL: "Full causal",
}

LIMIT_META = [
    ("demand", "Demand", "lim-demand"),
    ("assembly", "Assembly", "lim-assembly"),
    ("reducers", "Reducers", "lim-reducers"),
    ("roller_screws", "Roller screws", "lim-roller_screws"),
    ("hands", "Hands", "lim-hands"),
    ("motors", "Motors and magnets", "lim-motors"),
    ("export_controls", "Export controls", "lim-export_controls"),
]

LOOP_CASES = [
    (
        "default",
        "Default causal V1",
        "Data, cost, AI progress, supply limits and a random slump.",
    ),
    (
        "no supply limits",
        "No supply limits",
        "Removes factory assembly, component and export-control caps.",
    ),
    (
        "no cost loop",
        "No cost loop",
        "Turns off Wright’s law learning; unit cost stays at 2026 levels.",
    ),
    (
        "cost time trend",
        "Cost time trend",
        "Credits part of past cost falls to time instead of output.",
    ),
    (
        "supply only",
        "Supply only",
        "Costs and supply limits only; capability held at 2026.",
    ),
    (
        "no data loop",
        "No data loop",
        "Turns off deployment-data feedback into reliability.",
    ),
    (
        "capital loop",
        "Capital loop",
        "Funding responds to shipment surprises instead of one random slump.",
    ),
    (
        "no slump",
        "No slump",
        "Holds funding constant at 2026 levels across the decade.",
    ),
]

TASK_LABELS = {
    "tote_handling": "Tote handling",
    "palletising": "Palletising",
    "machine_tending": "Machine tending",
    "kitting_assembly": "Kitting & assembly",
}

REGION_LABELS = {
    "china": "China",
    "us": "US",
    "europe": "Europe",
}

TYPE_LABELS = {
    "humanoid": "Humanoid",
    "mobile_manipulator": "Mobile manipulator",
}

SENS_METRICS = [
    ("shipments_2035", "Humanoid shipments (2035)"),
    ("paid_hours_2035", "Paid hours (2035)"),
    ("us_cost_2035", "US cost/hr (2035)"),
    ("mtbi_2035", "MTBI (2035)"),
]

DATASETS = [
    (
        "observations.csv",
        "Headline anchor time series linked from assumptions.yaml",
        "docs/empirical-data.md",
    ),
    (
        "labor_market.csv",
        "Regional loaded wages, shift hours, task-cluster workers and payback notes",
        "docs/empirical-data.md",
    ),
    (
        "deployments.csv",
        "Harmonised deployments across industrial, cobot, AMR, mobile and humanoid",
        "docs/empirical-data.md",
    ),
    (
        "component_bom.csv",
        "Component BOM costs, Wright’s law ranges and substitution penalties",
        "docs/empirical-data.md",
    ),
    (
        "supply_chain_capacity.csv",
        "Component capacity, humanoid-equivalent ceilings, shares and lead times",
        "docs/empirical-data.md",
    ),
    (
        "capability_benchmarks.csv",
        "Lab evals, pilots and 2022–2026 MTBI/intervention anchors",
        "docs/capability-benchmarks.md",
    ),
    (
        "interventions.csv",
        "Robot hours and interventions by site, with who counted them",
        "docs/pooled-mtbi.md",
    ),
    (
        "sdl_observations.csv",
        "Observed self-driving lab deployments, throughput and discovery claims",
        "docs/self-driving-labs.md",
    ),
    (
        "sdl_economics.csv",
        "Self-driving laboratory capital, operating and assay economics",
        "docs/self-driving-labs.md",
    ),
]


def _attr(value: object) -> str:
    return escape(str(value), quote=True)


def _text(value: str) -> str:
    """Escape text from the data files, with typographic quotes."""
    value = re.sub(r'"([^"]*)"', "“\\1”", value).replace("'", "’")
    return escape(value)


def _num(thousands: float) -> str:
    """Format a figure held in thousands, to three significant figures."""
    value = float(thousands) * 1000
    if not math.isfinite(value):
        return "—"
    if value == 0:
        return "0"
    if abs(value) >= 1e6:
        return f"{value / 1e6:.3g} million"
    return f"{int(float(f'{value:.3g}')):,}"


def _num_short(thousands: float) -> str:
    """Compact label for SVG axes and KPI sub-labels."""
    value = float(thousands) * 1000
    if not math.isfinite(value):
        return "—"
    if value == 0:
        return "0"
    if abs(value) >= 1e6:
        return f"{value / 1e6:.3g}M"
    if abs(value) >= 1e3:
        return f"{value / 1e3:.3g}k"
    return f"{value:.0f}"


def _fmt_hours_m(millions: float) -> str:
    if not math.isfinite(millions):
        return "—"
    if millions >= 1000:
        return f"{millions / 1000:.2g} billion"
    if millions >= 10:
        return f"{millions:,.0f}M"
    return f"{millions:.1f}M"


def _fmt_usd(val: float) -> str:
    if not math.isfinite(val):
        return "—"
    if val >= 1000:
        return f"${val:,.0f}"
    if val >= 100:
        return f"${val:.0f}"
    return f"${val:.2f}"


def _fmt_num_auto(val: float) -> str:
    if not math.isfinite(val):
        return "—"
    if val >= 100:
        return f"{val:,.0f}"
    if val >= 10:
        return f"{val:.1f}"
    return f"{val:.2f}"


def _fmt_raw_count(raw: float) -> str:
    """Format an unscaled robot count (such as backtest CSV values)."""
    return f"{int(round(float(raw))):,}"


def _fmt_ks(val: float) -> str:
    """Show 3 decimals just below 0.10 so rounding matches the materiality tag."""
    if 0.095 <= val < analysis.MATERIAL_DISTANCE:
        return f"{val:.3f}"
    return f"{val:.2f}"


def _clean_linear_max(max_val: float) -> tuple[float, list[float]]:
    """Choose a clean upper axis bound and 4–6 evenly spaced ticks >= max_val."""
    if max_val <= 0:
        return 100.0, [0, 25, 50, 75, 100]
    raw_step = max_val / 5.0
    mag = 10 ** math.floor(math.log10(raw_step))
    norm = raw_step / mag
    if norm <= 1:
        step = mag
    elif norm <= 1.5:
        step = 1.5 * mag
    elif norm <= 2:
        step = 2 * mag
    elif norm <= 2.5:
        step = 2.5 * mag
    elif norm <= 3:
        step = 3 * mag
    elif norm <= 5:
        step = 5 * mag
    else:
        step = 10 * mag
    count = max(4, math.ceil(max_val / step))
    top = count * step
    return top, [i * step for i in range(count + 1)]


def _linkify_sources(source: str, fallback_label: str) -> str:
    """Turn single or labelled multi-URL source strings into valid HTML links."""
    matches = list(URL_RE.finditer(source))
    if not matches:
        return ""
    parts: list[str] = []
    pos = 0
    for idx, match in enumerate(matches):
        url = match.group(1).rstrip(".,;)")
        prefix = source[pos : match.start()].strip(" ;,")
        label = prefix.rstrip(":").strip()
        if not label:
            label = f"Source {idx + 1}" if len(matches) > 1 else fallback_label
        parts.append(
            f'<a href="{_attr(url)}" target="_blank" rel="noopener noreferrer">'
            f"{escape(label)}</a>"
        )
        pos = match.end()
    return f'<span class="source-links">Sources: {" · ".join(parts)}</span>'


def _format_assumption_value(entry: dict[str, Any]) -> str:
    """Render an assumption value or distribution compactly and clearly."""
    if "distribution" in entry:
        spec = entry["distribution"]
        t = spec["type"]
        if t == "triangular":
            return f"tri ({spec['low']} / {spec['mode']} / {spec['high']})"
        if t == "lognormal":
            if "median" in spec:
                return f"lognorm (med {spec['median']}, σ {spec['log_sd']})"
            return f"lognorm (μ {spec['log_mean']}, σ {spec['log_sd']})"
        if t == "normal":
            return f"norm (μ {spec['mean']}, σ {spec['sd']})"
        if t == "beta":
            return f"beta (α {spec['alpha']}, β {spec['beta']})"
        params = ", ".join(f"{k}={v}" for k, v in spec.items() if k != "type")
        return f"{t}({params})"
    val = entry["value"]
    if isinstance(val, dict):
        keys = set(val)
        if keys == {"p10", "p90"}:
            return f"lognorm p10–p90: {val['p10']:g}–{val['p90']:g}"
        if keys == {"low", "mode", "high"}:
            return f"tri: {val['low']:g} / {val['mode']:g} / {val['high']:g}"
        items = []
        for k, v in val.items():
            if isinstance(v, dict):
                inner = ", ".join(f"{ik}: {iv}" for ik, iv in v.items())
                items.append(f"{k}: ({inner})")
            else:
                items.append(f"{k}: {v}")
        return "; ".join(items)
    return str(val)


def _quantiles_dict(paths: dict[int, np.ndarray]) -> dict[int, np.ndarray]:
    return {y: np.percentile(s, [10, 50, 90]) for y, s in paths.items()}


def _causal_quantiles_dict(
    sample: np.ndarray, years: tuple[int, ...] = causal.YEARS
) -> dict[int, np.ndarray]:
    low, mid, high = analysis.quantiles(sample)
    return {
        year: np.array([float(low[i]), float(mid[i]), float(high[i])])
        for i, year in enumerate(years)
    }


def _table(
    caption: str,
    headers: list[str],
    rows: list[tuple[Any, ...]],
    numeric: tuple[int, ...] = (),
    tbody_id: str | None = None,
    row_attrs: list[str] | None = None,
    data_labels: list[str] | None = None,
) -> str:
    def cells(row: tuple[Any, ...]) -> str:
        out = f'<th scope="row">{row[0]}</th>'
        for i, cell in enumerate(row[1:], 1):
            cls = ' class="n"' if i in numeric else ""
            dl = (
                f' data-label="{_attr(data_labels[i])}"'
                if data_labels and i < len(data_labels)
                else ""
            )
            out += f"<td{cls}{dl}>{cell}</td>"
        return out

    head = "".join(
        f'<th scope="col" class="n">{h}</th>'
        if i in numeric
        else f'<th scope="col">{h}</th>'
        for i, h in enumerate(headers)
    )
    body_parts = []
    for idx, r in enumerate(rows):
        attr = f" {row_attrs[idx]}" if row_attrs else ""
        body_parts.append(f"<tr{attr}>{cells(r)}</tr>")
    tid = f' id="{_attr(tbody_id)}"' if tbody_id else ""
    return (
        f'<div class="scroll" tabindex="0" role="region" aria-label="{_attr(caption)}">'
        f"<table><caption>{caption}</caption><thead><tr>{head}</tr></thead>"
        f"<tbody{tid}>{''.join(body_parts)}</tbody></table></div>"
    )


class Chart:
    """Reusable SVG line/band chart."""

    def __init__(
        self,
        years: list[int],
        ticks: list[float],
        log: bool = False,
        fmt=_num_short,
        compact: bool = False,
    ):
        self.years = years
        self.ticks = ticks
        self.log = log
        self.fmt = fmt
        if compact:
            self.w, self.h, self.left, self.right, self.top, self.bottom = (
                WC,
                HC,
                LEFTC,
                RIGHTC,
                TOPC,
                BOTTOMC,
            )
        else:
            self.w, self.h, self.left, self.right, self.top, self.bottom = (
                W,
                H,
                LEFT,
                RIGHT,
                TOP,
                BOTTOM,
            )

    def x(self, year: int) -> float:
        first, last = self.years[0], self.years[-1]
        span = max(1, last - first)
        return (
            self.left
            + 12
            + (year - first) / span * (self.w - self.left - self.right - 24)
        )

    def y(self, value: float) -> float:
        f = math.log if self.log else float
        low, high = f(self.ticks[0]), f(self.ticks[-1])
        return (
            self.h
            - self.bottom
            - (f(value) - low) / (high - low) * (self.h - self.top - self.bottom)
        )

    def line(self, points: list[tuple[int, float]], css: str) -> str:
        path = " ".join(f"{self.x(a):.1f},{self.y(b):.1f}" for a, b in points)
        return f'<polyline class="line {css}" points="{path}"/>'

    def dots(
        self, points: list[tuple[int, float]], css: str, label: str, fmt=None
    ) -> str:
        formatter = fmt or self.fmt
        out = []
        for a, b in points:
            tip = f"{a} · {label}: {formatter(b)}"
            cx, cy = self.x(a), self.y(b)
            out.append(
                f"<g>"
                f'<circle class="hit" cx="{cx:.1f}" cy="{cy:.1f}" r="11" '
                f'tabindex="0" data-tip="{_attr(tip)}"/>'
                f'<circle class="dot {css}" cx="{cx:.1f}" cy="{cy:.1f}" r="3.8"/>'
                f"<title>{escape(tip)}</title></g>"
            )
        return "".join(out)

    def band(self, quantiles: dict[int, np.ndarray], css: str = "") -> str:
        upper = [(y, float(q[2])) for y, q in quantiles.items()]
        lower = [(y, float(q[0])) for y, q in quantiles.items()][::-1]
        path = " ".join(f"{self.x(a):.1f},{self.y(b):.1f}" for a, b in upper + lower)
        cls = f"band {css}".strip()
        return f'<polygon class="{cls}" points="{path}"/>'

    def svg(
        self, name: str, description: str, marks: str, year_step: int | None = None
    ):
        grid = []
        for idx, t in enumerate(self.ticks):
            gy = self.y(t)
            cls = "grid-zero" if (not self.log and idx == 0 and t == 0) else "grid"
            grid.append(
                f'<line class="{cls}" x1="{self.left}" x2="{self.w - self.right}" '
                f'y1="{gy:.1f}" y2="{gy:.1f}"/>'
                f'<text x="{self.left - 8}" y="{gy + 4:.1f}" text-anchor="end">'
                f"{escape(self.fmt(t))}</text>"
            )
        step = year_step or (2 if len(self.years) > 11 else 1)
        shown = list(self.years[::step])
        if self.years[-1] not in shown:
            if step > 1 and shown and (self.years[-1] - shown[-1]) < step:
                shown[-1] = self.years[-1]
            else:
                shown.append(self.years[-1])
        axis = "".join(
            f'<text x="{self.x(y):.1f}" y="{self.h - 10}" text-anchor="middle">'
            f"{y}</text>"
            for y in shown
        )
        return (
            f'<div class="scroll" tabindex="0" role="region" '
            f'aria-label="{_attr(name)} chart">'
            f'<svg viewBox="0 0 {self.w} {self.h}" role="group" '
            f'aria-label="{_attr(name)}. {_attr(description)}">'
            f"{''.join(grid)}{axis}{marks}</svg></div>"
        )


def _legend(*items: tuple[str, str]) -> str:
    keys = "".join(f'<li><span class="key {c}"></span>{t}</li>' for c, t in items)
    return f'<ul class="legend">{keys}</ul>'


def _humanoid_chart_block(
    models: dict[str, dict[int, np.ndarray]],
    past_humanoid: list[tuple[int, float]],
) -> str:
    """The published model with its range, and the medians of its rivals."""
    chosen = decision.DEFAULT[decision.HUMANOIDS]
    published = models[chosen]
    rivals_shown = [name for name in models if name != chosen]
    first_year = past_humanoid[0][0] if past_humanoid else min(published)
    years = list(range(first_year, max(published) + 1))
    chart = Chart(years, [10, 100, 1000, 10000], log=True, fmt=_num_short)

    label = MODEL_LABELS[chosen]
    marks = chart.band(published, "")
    legend = [("s3", "Observed"), ("s1", f"{label} median"), ("range-s1", "80% range")]
    for name, css, key in zip(rivals_shown, ("s4", "s2"), ("dash", "s2"), strict=True):
        median = [(y, float(q[1])) for y, q in models[name].items()]
        marks += chart.line(median, css)
        marks += chart.dots(median, css, f"{MODEL_LABELS[name].lower()} median", _num)
        legend.append((key, f"{MODEL_LABELS[name]} median"))
    median = [(y, float(q[1])) for y, q in published.items()]
    marks += chart.line(median, "s1")
    marks += chart.dots(median, "s1", f"{label.lower()} median", _num)
    if past_humanoid:
        if len(past_humanoid) > 1:
            marks += chart.line(past_humanoid, "s3")
        marks += chart.dots(past_humanoid, "s3", "observed (approx.)", _num)

    order = [chosen, *rivals_shown]
    rows = [
        (y, *(_num(models[name][y][i]) for name in order for i in range(3)))
        for y in sorted(published)
    ]
    name = "Humanoid shipments a year"
    svg_html = chart.svg(name, "Forecasts to 2035 on a log scale", marks)
    return (
        '<div class="chart-card">'
        f'<h3 class="chart-title" style="margin-top:0">{name}</h3>'
        '<p class="chart-sub">All uses worldwide, logarithmic scale (each gridline is '
        "10× the one below)</p>"
        f"<figure>{_legend(*legend)}{svg_html}"
        f"<figcaption>The published forecast is the {label.lower()} model. The other "
        "lines are rival models, and the gaps between them do not show which is "
        "right. The 2025 observation is approximate; 2026 combines Counterpoint’s "
        "Jan–Sep floor with a Q4 guess.</figcaption></figure>"
        "<details><summary>Humanoid shipments: data table</summary>"
        + _table(
            "Humanoid shipments a year by model",
            ["Year"]
            + [f"{MODEL_LABELS[m]} {q}" for m in order for q in ("p10", "p50", "p90")],
            rows,
            tuple(range(1, 10)),
        )
        + "</details></div>"
    )


def _industrial_chart_block(
    industrial: dict[int, np.ndarray],
    past_industrial: list[tuple[int, float]],
) -> str:
    years = list(range(past_industrial[0][0], max(industrial) + 1))
    max_p90 = max(float(q[2]) for q in industrial.values())
    _, ticks = _clean_linear_max(max_p90)
    chart = Chart(years, ticks, log=False, fmt=_num_short)

    medians = [(y, float(q[1])) for y, q in industrial.items()]
    marks = chart.band(industrial, "") + chart.line(medians, "s1")
    marks += chart.dots(medians, "s1", "baseline median", _num)
    if past_industrial:
        marks += chart.line(past_industrial, "s3")
        marks += chart.dots(past_industrial, "s3", "observed (IFR)", _num)

    rows = [
        (y, _num(q[0]), _num(q[1]), _num(q[2])) for y, q in sorted(industrial.items())
    ]
    name = "Industrial robot installations a year"
    ind_legend = _legend(
        ("s3", "Observed (IFR)"),
        ("s1", "Baseline median"),
        ("range-s1", "80% range"),
    )
    ind_svg = chart.svg(name, "Observed 2016–2025 and baseline to 2035", marks)
    return (
        '<div class="chart-card">'
        f'<h3 class="chart-title" style="margin-top:0">{name}</h3>'
        '<p class="chart-sub">Mature market benchmark, IFR definition, linear scale '
        f"(axis extends to {_num(ticks[-1])} to cover the 2035 90th percentile)</p>"
        f"<figure>{ind_legend}{ind_svg}"
        "<figcaption>Observed figures from 2016 to 2020 are rounded. The IFR’s own "
        "forecast stops at 2029; later years extrapolate the baseline. Do not add "
        "industrial installations and humanoid shipments together—they can "
        "overlap.</figcaption>"
        "</figure>"
        "<details><summary>Industrial installations: data table</summary>"
        + _table(
            "Industrial installations a year, baseline forecast to 2035",
            ["Year", "10th percentile", "Median", "90th percentile"],
            rows,
            (1, 2, 3),
        )
        + "</details></div>"
    )


def _causal_north_star_blocks(
    result: causal.Result, robot_cost: np.ndarray, register: dict[str, Any]
) -> str:
    years = list(causal.YEARS)
    mobile = len(causal.MOBILE)

    # 1. Paid autonomous robot-hours (million hours/year)
    paid_sample = result.paid_hours[..., :mobile].sum(axis=(2, 3))
    paid_q = _causal_quantiles_dict(paid_sample)
    max_paid = max(float(q[2]) for q in paid_q.values())
    _, paid_ticks = _clean_linear_max(max_paid)
    paid_chart = Chart(
        years,
        paid_ticks,
        fmt=lambda v: f"{v:,.0f}M" if v > 0 else "0",
        compact=True,
    )
    paid_med = [(y, float(q[1])) for y, q in paid_q.items()]
    paid_marks = paid_chart.band(paid_q, "s2") + paid_chart.line(paid_med, "s2")
    paid_marks += paid_chart.dots(paid_med, "s2", "paid hours median", _fmt_hours_m)

    paid_svg = paid_chart.svg(
        "Paid autonomous robot-hours",
        "Causal V1 forecast 2026 to 2035",
        paid_marks,
        year_step=3,
    )
    paid_card = (
        '<div class="chart-card">'
        '<h3 class="chart-title" style="margin-top:0">Paid autonomous robot-hours</h3>'
        '<p class="chart-sub">Mobile robots in China, US &amp; Europe '
        "(million hrs/yr)</p>"
        f"<figure>{_legend(('s2', 'Causal V1 median'), ('range-s2', '80% range'))}"
        f"{paid_svg}"
        "<figcaption>Strips out R&amp;D units, demos, subsidies and teleoperation. "
        f"Median reaches {_fmt_hours_m(paid_q[2035][1])} hours in 2035.</figcaption>"
        "</figure></div>"
    )

    # 2. US cost per useful hour vs US loaded wage (humanoid tote handling)
    us_idx = causal.REGIONS.index("us")
    cost_sample = result.cost[:, :, us_idx, 0, 0]
    cost_q = _causal_quantiles_dict(cost_sample)
    us_wage_2026 = float(register["causal"]["wage"]["value"]["us"]["mode"])
    us_wage_g = float(register["causal"]["wage_growth"]["value"]["us"])
    wage_pts = [(y, us_wage_2026 * (1 + us_wage_g) ** (y - 2026)) for y in years]
    max_cost = max(
        max(float(q[2]) for q in cost_q.values()),
        max(v for _, v in wage_pts),
    )
    # Cap outlier 2026 cost axis so the parity crossing stays legible
    axis_cap = min(max_cost, max(160.0, wage_pts[-1][1] * 3.0))
    _, cost_ticks = _clean_linear_max(axis_cap)
    top_tick = cost_ticks[-1]

    clipped_q = {y: np.clip(q, 0, top_tick) for y, q in cost_q.items()}
    cost_med_clipped = [(y, min(float(q[1]), top_tick)) for y, q in cost_q.items()]
    cost_chart = Chart(
        years,
        cost_ticks,
        fmt=lambda v: f"${v:,.0f}",
        compact=True,
    )
    cost_marks = cost_chart.band(clipped_q, "s2")
    cost_marks += cost_chart.line(wage_pts, "s4")
    cost_marks += cost_chart.line(cost_med_clipped, "s2")
    cost_marks += cost_chart.dots(
        [(y, float(q[1])) for y, q in cost_q.items() if float(q[1]) <= top_tick],
        "s2",
        "cost/useful hr median",
        _fmt_usd,
    )
    wy = cost_chart.y(wage_pts[-1][1])
    cost_marks += (
        f'<text class="ref-label" x="{cost_chart.x(2035):.1f}" y="{wy - 6:.1f}" '
        f'text-anchor="end">US wage ({_fmt_usd(wage_pts[-1][1])}/hr)</text>'
    )
    clipped_note = (
        f" The 2026–2027 upper range above ${top_tick:,.0f}/hr is clipped for "
        "readability."
        if max_cost > top_tick
        else ""
    )

    cost_legend = _legend(
        ("s2", "Cost/hr median"),
        ("range-s2", "80% range"),
        ("dash", "US loaded wage"),
    )
    cost_svg = cost_chart.svg(
        "US cost per useful hour", "Humanoid cost vs US wage", cost_marks, year_step=3
    )
    cost_card = (
        '<div class="chart-card">'
        '<h3 class="chart-title" style="margin-top:0">'
        "US cost per useful hour vs. wage</h3>"
        '<p class="chart-sub">Humanoid tote handling, constant 2026 US$/hr</p>'
        f"<figure>{cost_legend}{cost_svg}"
        f"<figcaption>Compares robot cost per human-equivalent hour against a "
        f"{_fmt_usd(us_wage_2026)}/hr US loaded wage growing {us_wage_g:.0%}/yr."
        f"{clipped_note}"
        "</figcaption></figure></div>"
    )

    # 3. North Star snapshot table (2026, 2030, 2035)
    mtbi = result.mtbi[:, :, 0, 0]
    h95 = mtbi * causal.H95_FACTOR
    sup = result.supervision[:, :, 0, 0]
    ceil = analysis.component_ceiling(result)

    def snap_row(label: str, sample: np.ndarray, fmt) -> tuple[str, ...]:
        qs = analysis.quantiles(sample)
        cells: list[str] = [label]
        for yi in (0, 4, 9):
            cells.append(
                f"{fmt(qs[1, yi])}"
                f'<span class="muted-note">{fmt(qs[0, yi])} – {fmt(qs[2, yi])}</span>'
            )
        return tuple(cells)

    snap_rows = [
        snap_row("Paid autonomous hours (mobile, V1)", paid_sample, _fmt_hours_m),
        snap_row("MTBI, hrs (humanoid totes)", mtbi, _fmt_num_auto),
        snap_row("H95 unattended horizon, hrs", h95, _fmt_num_auto),
        snap_row("Supervision, min / operating hr", sup, lambda v: f"{v:.1f}"),
        snap_row(
            "Humanoid production cost (China), "
            f"{MODEL_LABELS[decision.DEFAULT[decision.ROBOT_COST]].lower()} model",
            robot_cost,
            _fmt_usd,
        ),
        snap_row("Component ceiling (humanoid eq./yr)", ceil, _num),
    ]
    snap_table = _table(
        "Causal model V1 North Star snapshot (median, with 10%–90% range)",
        ["Metric", "2026", "2030", "2035"],
        snap_rows,
        (1, 2, 3),
    )

    return f'<div class="two-col">{paid_card}{cost_card}</div>{snap_table}'


def _causal_diagram() -> str:
    """Hand-crafted SVG matching the causal graph in docs/causal-model.md."""
    return """<div class="chart-card">
<h3 class="chart-title" style="margin-top:0">Causal model V1 architecture</h3>
<p class="chart-sub">Solid lines show forward drivers; dashed teal lines show feedback
loops from deployment.</p>
<div class="scroll" tabindex="0" role="region" aria-label="Causal model feedback
diagram">
<svg class="diagram" viewBox="0 0 820 306" role="img" aria-label="Causal diagram
linking AI progress, deployment data, capability MTBI, cost per useful hour, V1
demand, supply limits, capital, policy, and total humanoid shipments.">
  <defs>
    <marker id="arr" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6"
    markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="var(--slate)"/>
    </marker>
    <marker id="arr-loop" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6"
    markerHeight="6" orient="auto-start-reverse">
      <path d="M 0 1 L 10 5 L 0 9 z" fill="var(--causal)"/>
    </marker>
  </defs>
  <!-- Forward edges -->
  <path class="diagram-edge" d="M 145 45 L 185 45" marker-end="url(#arr)"/>
  <path class="diagram-edge" d="M 325 45 L 365 45" marker-end="url(#arr)"/>
  <path class="diagram-edge" d="M 505 45 L 545 45" marker-end="url(#arr)"/>
  <path class="diagram-edge" d="M 615 70 L 615 110" marker-end="url(#arr)"/>
  <path class="diagram-edge" d="M 685 135 L 712 135" marker-end="url(#arr)"/>
  <path class="diagram-edge" d="M 80 110 L 80 70" marker-end="url(#arr)"/>
  <path class="diagram-edge" d="M 145 135 L 185 135" marker-end="url(#arr)"/>
  <path class="diagram-edge" d="M 255 160 L 255 178 L 565 178 L 565 160"
  marker-end="url(#arr)"/>
  <path class="diagram-edge" d="M 505 135 L 545 135" marker-end="url(#arr)"/>
  <path class="diagram-edge" d="M 435 110 L 435 90 L 585 90 L 585 70"
  marker-end="url(#arr)"/>
  <path class="diagram-edge" d="M 325 213 L 345 213 L 345 58 L 365 58"
  marker-end="url(#arr)"/>
  <!-- Feedback loops routed cleanly outside all node boxes -->
  <path class="diagram-edge loop" d="M 590 160 L 590 210 L 525 210 L 525 58 L 505 58"
  marker-end="url(#arr-loop)"/>
  <path class="diagram-edge loop" d="M 615 160 L 615 262 L 165 262 L 165 58 L 185 58"
  marker-end="url(#arr-loop)"/>
  <path class="diagram-edge loop" d="M 640 160 L 640 292 L 80 292 L 80 160"
  marker-end="url(#arr-loop)"/>
  <!-- Edge labels with generous clearance -->
  <text class="diagram-edge-label" x="522" y="226" text-anchor="end">Wright’s law
  (cost)</text>
  <text class="diagram-edge-label" x="196" y="254">Data flywheel (MTBI)</text>
  <text class="diagram-edge-label" x="100" y="284">Capital feedback</text>
  <!-- Nodes row 1 (y=20..70) -->
  <g class="diagram-node" transform="translate(15,20)">
    <rect width="130" height="50" rx="6"/>
    <text x="65" y="23" text-anchor="middle">AI progress</text>
    <text class="sub" x="65" y="38" text-anchor="middle">compute &amp; algos</text>
  </g>
  <g class="diagram-node accent" transform="translate(185,20)">
    <rect width="140" height="50" rx="6"/>
    <text x="70" y="23" text-anchor="middle">Capability</text>
    <text class="sub" x="70" y="38" text-anchor="middle">MTBI, H95, speed</text>
  </g>
  <g class="diagram-node accent" transform="translate(365,20)">
    <rect width="140" height="50" rx="6"/>
    <text x="70" y="23" text-anchor="middle">Unit economics</text>
    <text class="sub" x="70" y="38" text-anchor="middle">cost/hr &amp; payback</text>
  </g>
  <g class="diagram-node" transform="translate(545,20)">
    <rect width="140" height="50" rx="6"/>
    <text x="70" y="23" text-anchor="middle">V1 demand</text>
    <text class="sub" x="70" y="38" text-anchor="middle">Bass adoption</text>
  </g>
  <!-- Nodes row 2 (y=110..160) -->
  <g class="diagram-node" transform="translate(15,110)">
    <rect width="130" height="50" rx="6"/>
    <text x="65" y="23" text-anchor="middle">Capital</text>
    <text class="sub" x="65" y="38" text-anchor="middle">slump / loop</text>
  </g>
  <g class="diagram-node" transform="translate(185,110)">
    <rect width="140" height="50" rx="6"/>
    <text x="70" y="23" text-anchor="middle">Supply limits</text>
    <text class="sub" x="70" y="38" text-anchor="middle">assembly &amp; parts</text>
  </g>
  <g class="diagram-node" transform="translate(365,110)">
    <rect width="140" height="50" rx="6"/>
    <text x="70" y="23" text-anchor="middle">Policy &amp; trade</text>
    <text class="sub" x="70" y="38" text-anchor="middle">tariffs, bans, safety</text>
  </g>
  <g class="diagram-node accent" transform="translate(545,110)">
    <rect width="140" height="50" rx="6"/>
    <text x="70" y="23" text-anchor="middle">V1 deliveries</text>
    <text class="sub" x="70" y="38" text-anchor="middle">min(demand, supply)</text>
  </g>
  <g class="diagram-node output" transform="translate(712,110)">
    <rect width="94" height="50" rx="6"/>
    <text x="47" y="23" text-anchor="middle">Total</text>
    <text class="sub" x="47" y="38" text-anchor="middle">shipments</text>
  </g>
  <!-- Node row 3 (y=192..234) -->
  <g class="diagram-node" transform="translate(185,192)">
    <rect width="140" height="42" rx="6"/>
    <text x="70" y="19" text-anchor="middle">Wages &amp; shifts</text>
    <text class="sub" x="70" y="33" text-anchor="middle">China, US, Europe</text>
  </g>
</svg>
</div>
<figcaption>Total worldwide humanoid shipments add V1 deliveries in China, the US and
Europe to V1 rest-of-world deliveries and humanoids for other uses (about 82% of H1
2026 shipments).</figcaption></div>"""


def _binding_block(result: causal.Result) -> str:
    """Stacked bar SVG chart showing binding limits 2027–2035 (worldwide humanoids)."""
    shares = analysis.binding_shares(result.binding_world)  # (year, limit)
    years = list(causal.YEARS[1:])  # 2027..2035 (2026 is fixed observed)
    sw, sh = 720, 260
    left, right, top, bottom = 48, 20, 18, 34
    plot_w = sw - left - right
    plot_h = sh - top - bottom
    bar_slot = plot_w / len(years)
    bar_w = bar_slot * 0.68

    limit_indices = {name: i for i, name in enumerate(causal.LIMITS)}
    marks = []
    for pct in (0, 25, 50, 75, 100):
        gy = top + plot_h * (1 - pct / 100)
        cls = "grid-zero" if pct == 0 else "grid"
        marks.append(
            f'<line class="{cls}" x1="{left}" x2="{sw - right}" '
            f'y1="{gy:.1f}" y2="{gy:.1f}"/>'
            f'<text x="{left - 8}" y="{gy + 4:.1f}" text-anchor="end">{pct}%</text>'
        )

    table_rows = []
    for yi, year in enumerate(years, start=1):
        cx = left + (yi - 1) * bar_slot + (bar_slot - bar_w) / 2
        y_top = top + plot_h
        row_cells: list[str] = [str(year)]
        for key, label, css in LIMIT_META:
            val = float(shares[yi, limit_indices[key]])
            row_cells.append(f"{val:.0%}")
            if val <= 0.002:
                continue
            bh = val * plot_h
            y_top -= bh
            tip = f"{year} · {label}: {val:.1%} of runs"
            marks.append(
                f'<rect class="stack-rect" x="{cx:.1f}" y="{y_top:.1f}" '
                f'width="{bar_w:.1f}" height="{bh:.1f}" '
                f'fill="var(--{css})" data-tip="{_attr(tip)}">'
                f"<title>{escape(tip)}</title></rect>"
            )
        marks.append(
            f'<text x="{cx + bar_w / 2:.1f}" y="{sh - 10}" text-anchor="middle">'
            f"{year}</text>"
        )
        table_rows.append(tuple(row_cells))

    legend = _legend(*((f"swatch {css}", label) for _, label, css in LIMIT_META))
    svg = (
        '<div class="scroll" tabindex="0" role="region" '
        'aria-label="Binding limits chart">'
        f'<svg viewBox="0 0 {sw} {sh}" role="group" '
        f'aria-label="Share of causal runs limited by each bottleneck, 2027 to 2035">'
        f"{''.join(marks)}</svg></div>"
    )
    table = _table(
        "What limits worldwide humanoid output (share of runs)",
        ["Year", *(label for _, label, _ in LIMIT_META)],
        table_rows,
        tuple(range(1, len(LIMIT_META) + 1)),
    )
    return (
        '<div class="chart-card">'
        '<h3 class="chart-title" style="margin-top:0">'
        "What limits humanoid output over time?</h3>"
        '<p class="chart-sub">Share of causal runs where each constraint binds '
        "worldwide (2026 is fixed observed).</p>"
        f"<figure>{legend}{svg}"
        "<figcaption>Assembly limits dominate in the late 2020s; component ceilings "
        "(especially hands and reducers) become more common in the 2030s. Hand and "
        "roller-screw capacities are guesses.</figcaption></figure>"
        f"<details><summary>Binding limits: data table</summary>{table}</details></div>"
    )


def _parity_block(result: causal.Result) -> str:
    """Task economic parity heatmap table (<= 24-month payback)."""
    rows = [r for r in analysis.parity(result) if r["type"] in TYPE_LABELS]
    check_years = (2028, 2030, 2032, 2035)
    rendered_rows = []
    for r in rows:
        reg = REGION_LABELS[r["region"]]
        typ = TYPE_LABELS[r["type"]]
        task = TASK_LABELS[r["task"]]
        yr = str(r["year"]) if r["year"] else "—"
        out = (
            f'<th scope="row">{reg} · {task}'
            f'<span class="muted-note">{typ}</span></th>'
            f'<td class="n"><span class="mono">{yr}</span></td>'
        )
        for y in check_years:
            share = float(r["shares"][y])
            pct = share * 42
            bg = f"color-mix(in srgb, var(--causal) {pct:.0f}%, transparent)"
            out += f'<td class="heat" style="background:{bg}">{share:.0%}</td>'
        rendered_rows.append(f"<tr>{out}</tr>")

    head = (
        '<th scope="col">Region · Task / Type</th>'
        '<th scope="col" class="n">50% year</th>'
        + "".join(f'<th scope="col" class="n">{y}</th>' for y in check_years)
    )

    return (
        '<div class="chart-card">'
        '<h3 class="chart-title" style="margin-top:0">'
        "When do tasks reach 24-month payback?</h3>"
        '<p class="chart-sub">Share of causal runs that have reached ≤24-month '
        "payback by each year (darker teal = higher share).</p>"
        '<div class="scroll" tabindex="0" role="region" '
        'aria-label="Task economic parity table">'
        "<table><caption>Task parity: share of runs reaching 24-month payback</caption>"
        f"<thead><tr>{head}</tr></thead><tbody>{''.join(rendered_rows)}</tbody></table></div>"
        "<figcaption>Chinese wages range from a low estimate to the pay in "
        "foreign-owned plants. Regional integration costs and arm prices are "
        "guesses.</figcaption></div>"
    )


def _sensitivity_block(
    sens_rows: list[dict[str, Any]],
) -> tuple[str, dict[str, list[dict[str, Any]]]]:
    """Top uncertain input drivers with JS metric tabs + full static table."""
    payload: dict[str, list[dict[str, Any]]] = {}
    for key, _ in SENS_METRICS:
        ranked = sorted(sens_rows, key=lambda r: -abs(r[key]))[:8]
        payload[key] = [
            {
                "input": r["input"],
                "status": r["status"],
                "value": round(float(r[key]), 3),
            }
            for r in ranked
        ]

    # Server-render default metric (shipments_2035) for no-JS visitors
    bars_html = []
    for r in payload["shipments_2035"]:
        v = r["value"]
        w = min(50.0, abs(v) * 50.0)
        left = 50.0 if v >= 0 else 50.0 - w
        cls = "pos" if v >= 0 else "neg"
        sign = "+" if v >= 0 else "−"
        bars_html.append(
            '<div class="sens-row">'
            '<div class="sens-name">'
            f'<code title="{_attr(r["input"])}">{escape(r["input"])}</code>'
            f'<span class="tag {r["status"]}">{r["status"]}</span></div>'
            '<div class="sens-track"><span class="sens-zero"></span>'
            f'<span class="sens-bar {cls}" '
            f'style="left:{left:.1f}%;width:{w:.1f}%"></span></div>'
            f'<div class="sens-val">{sign}{abs(v):.2f}</div></div>'
        )

    tabs = "".join(
        f'<button type="button" class="pill" role="tab" data-sens-metric="{key}" '
        f'aria-selected="{"true" if i == 0 else "false"}">{label}</button>'
        for i, (key, label) in enumerate(SENS_METRICS)
    )

    full_rows = [
        (
            f"<code>{escape(r['input'])}</code>",
            f'<span class="tag {r["status"]}">{r["status"]}</span>',
            f"{r['shipments_2035']:+.2f}",
            f"{r['paid_hours_2035']:+.2f}",
            f"{r['us_cost_2035']:+.2f}",
            f"{r['mtbi_2035']:+.2f}",
        )
        for r in sens_rows[:15]
    ]
    full_table = _table(
        "Top 15 uncertain inputs by largest rank correlation",
        ["Input", "Status", "Ships 2035", "Hours 2035", "US cost 2035", "MTBI 2035"],
        full_rows,
        (2, 3, 4, 5),
    )

    signs = {r["input"]: r for r in sens_rows}

    def _share_cell(row: dict[str, Any], measure: str) -> str:
        val = row[measure]
        if val < 0.005:
            return "—"
        lowers = signs[row["input"]][f"{measure}_2035"] < 0
        return f"{val:.0%}" + (" (−)" if lowers else "")

    priority_rows = []
    for rank, r in enumerate(analysis.leading(sens_rows, 2035), start=1):
        lead = priorities.lead(r["input"])
        issue_url = f"{priorities.REPOSITORY}{lead.issue}"
        priority_rows.append(
            (
                f"{rank}. <code>{escape(r['input'])}</code>",
                f'<span class="tag {r["status"]}">{r["status"]}</span>',
                f"{r['mean']:.0%}",
                _share_cell(r, "shipments"),
                _share_cell(r, "paid_hours"),
                _share_cell(r, "us_cost"),
                _share_cell(r, "mtbi"),
                f'<a href="{_attr(issue_url)}" target="_blank" '
                f'rel="noopener noreferrer">#{lead.issue}</a>',
                escape(lead.feasibility),
                escape(lead.evidence),
            )
        )
    priority_table = _table(
        "Top 10 guesses and estimates by 2035 variance share",
        [
            "Input",
            "Status",
            "Mean share",
            "Shipments",
            "Paid hours",
            "US cost",
            "MTBI",
            "Task",
            "Feasibility",
            "Evidence",
        ],
        priority_rows,
        (2, 3, 4, 5, 6),
    )

    html = (
        '<div class="chart-card">'
        '<h3 class="chart-title" style="margin-top:0">'
        "Which uncertain inputs move the forecast most?</h3>"
        '<p class="chart-sub">Spearman rank correlation across causal runs '
        "(teal = raises outcome, orange = lowers outcome).</p>"
        '<div class="tab-bar js-only" role="tablist" '
        f'aria-label="Outcome metric">{tabs}</div>'
        f'<div id="sens-bars" class="sens-list">{"".join(bars_html)}</div>'
        "<figcaption>Rankings depend on the prior ranges given to each input. Fixed "
        "values (such as wages and tariffs) cannot appear here.</figcaption>"
        "<details><summary>Sensitivity analysis: top 15 table</summary>"
        f"{full_table}</details>"
        "<details><summary>Research priorities (2035 variance share)</summary>"
        f"{priority_table}</details></div>"
    )
    return html, payload


def _policy_block(
    compare_rows: list[dict[str, Any]],
    register: dict[str, Any],
    compare_samples: int,
) -> tuple[str, list[dict[str, Any]]]:
    """Interactive loop/policy explorer + always-visible full comparison table."""
    loop_lookup = {k: (lbl, rat) for k, lbl, rat in LOOP_CASES}
    regimes = register.get("policy_regimes", {})

    cases_data: list[dict[str, Any]] = []
    loop_btns = []
    policy_btns = []
    for row in compare_rows:
        cid = row["case"]
        if cid in loop_lookup:
            label, rationale = loop_lookup[cid]
            group = "loop"
        else:
            label = cid.replace("-", " ").capitalize()
            rationale = regimes.get(cid, {}).get("rationale", "")
            group = "policy"
        max_ks = max(float(row["distance_shipments"]), float(row["distance_hours"]))
        material = cid != "default" and max_ks >= analysis.MATERIAL_DISTANCE
        item = {
            "case": cid,
            "label": label,
            "group": group,
            "rationale": rationale,
            "shipments_2030": round(float(row["shipments_2030"]), 2),
            "shipments_2035": round(float(row["shipments_2035"]), 2),
            "paid_hours_2035": round(float(row["paid_hours_2035"]), 2),
            "distance_shipments": round(float(row["distance_shipments"]), 3),
            "distance_hours": round(float(row["distance_hours"]), 3),
            "distance_regions": round(float(row["distance_regions"]), 3),
            "china_share": round(float(row["china_share"]), 3),
            "china_units": round(float(row["china_units"]), 2),
            "us_units": round(float(row["us_units"]), 2),
            "europe_units": round(float(row["europe_units"]), 2),
            "china_10k_year": row["china_10k_year"],
            "us_10k_year": row["us_10k_year"],
            "europe_10k_year": row["europe_10k_year"],
            "material": material,
        }
        cases_data.append(item)
        pressed = "true" if cid == "default" else "false"
        btn = (
            f'<button type="button" class="pill" data-case-name="{_attr(cid)}" '
            f'aria-pressed="{pressed}">{escape(label)}</button>'
        )
        if group == "loop":
            loop_btns.append(btn)
        else:
            policy_btns.append(btn)

    default_item = cases_data[0]
    max_units = (
        max(max(c["china_units"], c["us_units"], c["europe_units"]) for c in cases_data)
        or 1.0
    )
    reg_bar_parts = []
    for rg in causal.REGIONS:
        units = default_item[f"{rg}_units"]
        pct = min(100.0, units / max_units * 100.0)
        yr10k = default_item[f"{rg}_10k_year"] or "—"
        reg_bar_parts.append(
            '<div class="region-bar-row">'
            f'<div class="region-name">{REGION_LABELS[rg]}</div>'
            '<div class="region-track">'
            f'<span class="region-fill" style="width:{pct:.1f}%"></span>'
            f'<span class="region-base-marker" style="left:{pct:.1f}%"></span>'
            "</div>"
            f'<div class="region-stats">{_num(units)} units · '
            f"10k: {yr10k}</div></div>"
        )
    reg_bars = "".join(reg_bar_parts)

    explorer = f"""
<div class="case-groups js-only" role="group" aria-label="Choose a model structure or
policy regime">
  <div class="case-group-row"><span class="case-group-label">Model
  loops</span>{"".join(loop_btns)}</div>
  <div class="case-group-row"><span class="case-group-label">Policy
  regimes</span>{"".join(policy_btns)}</div>
</div>
<div id="explorer-card" class="explorer-card js-only" aria-live="polite">
  <div class="explorer-head">
    <h3 id="ex-title" class="explorer-title">{escape(default_item["label"])}</h3>
    <span id="ex-badge" class="tag estimated">Reference case</span>
  </div>
  <p id="ex-rationale"
  class="explorer-rationale">{escape(default_item["rationale"])}</p>
  <div class="explorer-metrics">
    <div class="ex-metric"><div class="ex-metric-label">Shipments 2030</div>
      <div id="ex-ships-2030"
      class="ex-metric-val">{_num_short(default_item["shipments_2030"])}</div>
      <div id="ex-ships-2030-d" class="ex-metric-delta">median, all uses</div></div>
    <div class="ex-metric"><div class="ex-metric-label">Shipments 2035</div>
      <div id="ex-ships-2035"
      class="ex-metric-val">{_num_short(default_item["shipments_2035"])}</div>
      <div id="ex-ships-2035-d" class="ex-metric-delta">median, all uses</div></div>
    <div class="ex-metric"><div class="ex-metric-label">Paid hours 2035</div>
      <div id="ex-hours-2035"
      class="ex-metric-val">{default_item["paid_hours_2035"]:,.0f}M</div>
      <div id="ex-hours-2035-d" class="ex-metric-delta">mobile robots, V1</div></div>
    <div class="ex-metric"><div class="ex-metric-label">Largest KS shift</div>
      <div id="ex-ks" class="ex-metric-val">0.00</div>
      <div id="ex-ks-d" class="ex-metric-delta">ships 0.00 · hrs 0.00</div></div>
  </div>
  <div class="chart-sub" style="margin-bottom:0.4rem">Cumulative V1 mobile robot
  deliveries (2026–2035, median). Blue line marks the default case.</div>
  <div id="ex-regions" class="region-bars">{reg_bars}</div></div>"""

    table_rows = []
    for c in cases_data:
        max_ks = max(c["distance_shipments"], c["distance_hours"])
        if c["case"] == "default":
            shift_cell = '<span class="tag estimated">Default</span>'
        elif c["material"]:
            shift_cell = f'{_fmt_ks(max_ks)} <span class="tag material">Material</span>'
        else:
            shift_cell = f'{_fmt_ks(max_ks)} <span class="tag minor">Minor</span>'
        table_rows.append(
            (
                escape(c["label"]),
                _num_short(c["shipments_2030"]),
                _num_short(c["shipments_2035"]),
                f"{c['paid_hours_2035']:,.0f}M",
                shift_cell,
                f"{c['china_share']:.0%}",
                _num_short(c["china_units"]),
                _num_short(c["us_units"]),
                _num_short(c["europe_units"]),
            )
        )
    table = _table(
        f"Loop ablations and policy regimes (median, {compare_samples:,} paired runs)",
        [
            "Case",
            "Ships 2030",
            "Ships 2035",
            "Hours 2035",
            "KS shift",
            "China share",
            "China units",
            "US units",
            "Europe units",
        ],
        table_rows,
        (1, 2, 3, 5, 6, 7, 8),
    )
    return explorer + table, cases_data


def _code(text: str) -> str:
    """Escape text, and turn `marks` into code."""
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", escape(text))


def _scenarios_block(summary: dict[str, Any]) -> str:
    """Scenario probabilities, what defines each, and the signpost monitor."""
    named = scenarios.SCENARIOS
    groups = summary["scenarios"]

    def median(row: dict[str, Any], key: str, year: int) -> float | None:
        return row["paths"][key][year][1] if "paths" in row else None

    rows = []
    for i, s in enumerate(named):
        ships, hours = (median(groups[i], k, 2035) for k in ("shipments", "paid_hours"))
        rows.append(
            (
                f'<a href="{REPO}/blob/main/scenarios/{s.slug}.md">'
                f"{escape(s.name)}</a>",
                f"{summary['prior'][i]:.0%}",
                f"{summary['current'][i]:.0%}",
                "—" if ships is None else _num(ships),
                "—" if hours is None else _fmt_hours_m(hours),
                _code(s.rule),
            )
        )
    table = _table(
        "Scenario probabilities, with medians for 2035",
        ["Scenario", "Start", "Now", "Shipments", "Paid hours", "Rule, in order"],
        rows,
        (1, 2, 3, 4),
    )
    records = summary["records"]
    posts = []
    for row in sorted(summary["signposts"], key=lambda r: (-r["largest"], r["id"])):
        post, record = row["signpost"], records.get(row["id"])
        if record:
            answer = "Yes" if record["outcome"] else "No"
            status = (
                f'<a href="{_attr(record["evidence"])}">{answer}</a>, '
                f"{record['confidence']:.0%} sure"
            )
        else:
            status = "Open"
        cells = [f"{post.id} · {_code(post.event)}", f"{row['chance']:.0%}", status]
        for i in range(len(named)):
            pair = [f"{row[key][i]:.0%}" if row[key] else "—" for key in ("yes", "no")]
            cells.append(" / ".join(pair))
        posts.append(tuple(cells))
    signposts = _table(
        "Signposts for 2027, and the probabilities if the answer is yes / no",
        ["Signpost", "Chance", "Status", *(s.name for s in named)],
        posts,
        tuple(range(3, 3 + len(named))),
    )
    unmodelled = "".join(
        f"<li><strong>{escape(name)}:</strong> {escape(what)}.</li>"
        for name, what in scenarios.UNMODELLED
    )
    settled = (
        f"{len(records)} of {len(scenarios.SIGNPOSTS)} signposts have evidence so far."
        if records
        else "No signpost has evidence yet, so both probabilities are the same."
    )
    return f"""{table}
      <p>{settled} Signposts at the top of the next table tell us most about which
      scenario is coming. Those at the bottom barely separate them.</p>
      <div class="wrap-heads">{signposts}</div>
      <details><summary>Signposts the model leaves out</summary>
      <p>Nothing in the model responds to these, so they cannot move the
      probabilities.</p>
      <ul class="clean-list">{unmodelled}</ul></details>"""


def _explorer_block(register: dict[str, Any]) -> str:
    """Form for the Assumption Explorer. explorer.js draws the results."""
    fields = []
    for c in explorer.CONTROLS:
        entry = register["causal"][c.name]
        spec = assumptions.values(register, "causal")[c.name]
        options = [
            f'<option value="">{escape(explorer.default_label(c, spec))}</option>'
        ]
        options += [
            f'<option value="{step}">{escape(explorer.show(c, step))}</option>'
            for step in c.steps
        ]
        fields.append(
            f'<div class="field"><label for="x-{c.name}">{escape(c.label)}</label>'
            f'<select id="x-{c.name}" name="{c.name}">{"".join(options)}</select>'
            f'<span class="field-note"><span class="tag {entry["status"]}">'
            f"{entry['status']}</span> <code>{c.name}</code></span></div>"
        )
    regimes = "".join(
        f'<option value="{_attr(name)}">'
        f"{escape(name.replace('-', ' ').capitalize())}</option>"
        for name in register["policy_regimes"]
    )
    fields.append(
        '<div class="field"><label for="x-policy">Trade and policy</label>'
        '<select id="x-policy" name="policy"><option value="">As assumed</option>'
        f"{regimes}</select>"
        '<span class="field-note"><code>policy_regimes</code></span></div>'
    )
    fields.append(
        '<div class="field"><label for="x-lab_feedback">Self-driving laboratories '
        'improve robot hardware</label><select id="x-lab_feedback" '
        'name="lab_feedback"><option value="">No</option><option value="on">Yes'
        '</option></select><span class="field-note"><code>sdl</code>, full causal '
        "model only</span></div>"
    )
    return f"""<p class="no-js">The explorer needs JavaScript. Without it, change
      <code>assumptions.yaml</code> and run <code>robotics-forecast simulate --model
      causal</code>. The charts on the other pages show the default results.</p>
      <form id="explorer-form" class="explorer-card js-only">
        <div class="field-grid">{"".join(fields)}</div>
        <div class="explorer-actions">
          <button type="submit" class="primary">Run the model</button>
          <button type="reset" class="pill">Back to defaults</button>
          <a id="x-challenge"
          href="{REPO}/issues/new?template=challenge-assumption.yml">Challenge an
          assumption</a>
        </div>
        <p id="x-status" class="chart-sub" role="status">Showing the default
        assumptions. The first run downloads Python, about 9 MB.</p>
      </form>
      <div id="explorer-results" class="js-only"></div>"""


def _calibration_chart(
    predictions: list[dict[str, str]],
    resolutions: list[dict[str, str]],
) -> str:
    """Render SVG calibration chart only once >= 20 questions have resolved."""
    pairs = [
        (s.probability, s.outcome)
        for s in scoring.collect(predictions, resolutions)
        if s.model is None
    ]
    if len(pairs) < scoring.MIN_CALIBRATION:
        return ""

    sw, sh, left, right, top, bottom = 460, 260, 52, 20, 18, 34
    pw, ph = sw - left - right, sh - top - bottom

    def px(v: float) -> float:
        return left + v * pw

    def py(v: float) -> float:
        return top + (1 - v) * ph

    marks = [
        f'<line class="grid" x1="{left}" x2="{sw - right}" '
        f'y1="{py(t):.1f}" y2="{py(t):.1f}"/>'
        f'<text x="{left - 8}" y="{py(t) + 4:.1f}" text-anchor="end">{t:.0%}</text>'
        f'<text x="{px(t):.1f}" y="{sh - 10}" text-anchor="middle">{t:.0%}</text>'
        for t in (0, 0.25, 0.5, 0.75, 1.0)
    ]
    marks.append(
        f'<line class="line s5" x1="{px(0):.1f}" y1="{py(0):.1f}" '
        f'x2="{px(1):.1f}" y2="{py(1):.1f}"/>'
    )
    pts = scoring.calibration(pairs)
    if len(pts) > 1:
        path = " ".join(f"{px(a):.1f},{py(b):.1f}" for a, b, _ in pts)
        marks.append(f'<polyline class="line s1" points="{path}"/>')
    for a, b, n in pts:
        tip = f"Mean forecast {a:.0%}, observed {b:.0%} (n={n})"
        marks.append(
            f'<circle class="hit" cx="{px(a):.1f}" cy="{py(b):.1f}" r="11" '
            f'data-tip="{_attr(tip)}"/>'
            f'<circle class="dot s1" cx="{px(a):.1f}" cy="{py(b):.1f}" r="4.5">'
            f"<title>{escape(tip)}</title></circle>"
        )
    return (
        '<div class="chart-card">'
        '<h3 class="chart-title" style="margin-top:0">Calibration curve</h3>'
        '<div class="scroll" tabindex="0" role="region" '
        'aria-label="Calibration chart">'
        f'<svg viewBox="0 0 {sw} {sh}" role="img" '
        'aria-label="Calibration plot of resolved forecasts">'
        f"{''.join(marks)}</svg></div></div>"
    )


# Questions about the finances of self-driving laboratory companies.
LAB_CAPITAL = {"F24", "F28"}


def _predictions_block(
    predictions: list[dict[str, str]],
    resolutions: list[dict[str, str]],
    scores: dict[str, float],
    topics: dict[str, str],
) -> str:
    history: dict[str, list[dict[str, str]]] = {}
    for row in sorted(predictions, key=lambda r: r["date"]):
        history.setdefault(row["id"], []).append(row)
    outcomes = scoring.latest_resolutions(resolutions)

    rows = []
    row_attrs = []
    for key in sorted(k for k in history if scoring.split_id(k)[1] is None):
        entries = history[key]
        row = entries[-1]
        prob = float(row["probability"])
        percent = f"{prob:.0%}"
        is_sdl = topics[key].startswith("lab_") or key in LAB_CAPITAL
        domain = "sdl" if is_sdl else "robotics"
        meter_cls = "meter sdl" if is_sdl else "meter"

        q_html = _text(row["question"])
        reason = (row.get("reason") or "").strip()
        if reason:
            q_html += f'<span class="muted-note">{_text(reason)}</span>'
        models = ", ".join(
            f"{name.lower()} {float(history[f'{key}-{m}'][-1]['probability']):.0%}"
            for m, name in translate.MODELS.items()
            if f"{key}-{m}" in history
        )
        if models:
            q_html += f'<span class="muted-note">Models alone: {models}</span>'
        if len(entries) > 1:
            hist_items = "".join(
                f"<li>{escape(e['date'])}: {float(e['probability']):.0%}"
                + (f" — {_text(e['reason'])}" if e.get("reason") else "")
                + "</li>"
                for e in entries[:-1]
            )
            q_html += (
                f'<details class="rev-history">'
                f"<summary>{len(entries) - 1} earlier estimate(s)</summary>"
                f"<ul>{hist_items}</ul></details>"
            )

        status_attr = "open"
        if key in outcomes:
            done = outcomes[key]
            status_attr = "resolved"
            word = {"1": "Yes", "0": "No", "void": "Void"}[done["outcome"]]
            o_cls = "outcome-yes" if word == "Yes" else "outcome-no"
            brier = scores.get(key)
            brier_html = (
                f'<span class="brier-inline">Brier {brier:.3f}</span>'
                if brier is not None
                else ""
            )
            ev = done.get("evidence", "").strip()
            if ev:
                outcome_cell = (
                    f'<a class="{o_cls}" href="{_attr(ev)}" target="_blank" '
                    f'rel="noopener noreferrer">{word}</a>{brier_html}'
                )
            else:
                outcome_cell = f'<span class="{o_cls}">{word}</span>{brier_html}'
        else:
            outcome_cell = "Open"

        meter = (
            f'<span class="meter-wrap">'
            f'<span class="{meter_cls}" aria-hidden="true">'
            f'<span style="width:{percent}"></span></span>{percent}</span>'
        )
        rows.append(
            (
                escape(key),
                q_html,
                meter,
                f'<span class="nw mono">{escape(row["resolves_by"])}</span>',
                outcome_cell,
            )
        )
        row_attrs.append(
            f'data-id="{_attr(key)}" data-domain="{domain}" '
            f'data-status="{status_attr}" data-date="{_attr(row["resolves_by"])}" '
            f'data-prob="{prob:.4f}"'
        )

    controls = (
        '<div class="controls js-only" role="region" '
        'aria-label="Filter and sort predictions">'
        '<button type="button" class="pill" data-pred-filter="all" '
        'aria-pressed="true">All</button>'
        '<button type="button" class="pill" data-pred-filter="robotics" '
        'aria-pressed="false">Robotics</button>'
        '<button type="button" class="pill" data-pred-filter="sdl" '
        'aria-pressed="false">Self-driving labs</button>'
        '<button type="button" class="pill" data-pred-filter="open" '
        'aria-pressed="false">Open</button>'
        '<button type="button" class="pill" data-pred-filter="resolved" '
        'aria-pressed="false">Resolved</button>'
        '<label class="control-group" for="pred-sort">Sort '
        '<select id="pred-sort">'
        '<option value="id">ID</option>'
        '<option value="date">Known by (soonest)</option>'
        '<option value="prob-desc">Probability (high–low)</option>'
        '<option value="prob-asc">Probability (low–high)</option>'
        "</select></label>"
        '<span id="pred-count" class="count-label">'
        f"{len(rows)} of {len(rows)} shown</span>"
        "</div>"
    )
    table = _table(
        "Dated predictions",
        ["ID", "Question", "Probability", "Known by", "Outcome"],
        rows,
        tbody_id="pred-tbody",
        row_attrs=row_attrs,
        data_labels=["ID", "Question", "Probability", "Known by", "Outcome"],
    )
    empty = (
        '<p id="pred-empty" class="empty-msg hidden">'
        "No predictions match this filter.</p>"
    )
    return f'{controls}<div class="stack">{table}{empty}</div>'


def _backtest_block(
    rows: list[dict[str, str]],
    bt_winners: list[dict[str, Any]],
    bt_published: list[dict[str, Any]],
    bt_learning: list[dict[str, Any]],
    assumed_learning_rate: str,
) -> str:
    years = [int(r["year"]) for r in rows]
    chart = Chart(years, [400, 500, 600, 700], fmt=_num_short)
    series = [
        ("actual", "s3", "Observed (IFR)"),
        ("forecast", "s1", "IFR 2022 forecast"),
        ("last_known", "s5", "No change from 2021"),
    ]
    marks = ""
    for column, css, label in series:
        points = [(int(r["year"]), float(r[column]) / 1000) for r in rows]
        marks += chart.line(points, css) + chart.dots(points, css, label, _num)

    err_ifr = scoring.mean_absolute_percentage_error(rows, "forecast")
    err_naive = scoring.mean_absolute_percentage_error(rows, "last_known")
    name = "Industrial robot installations, IFR 2022 backtest"
    # Note: backtests/ifr_2022_forecast.csv stores raw robot counts, not thousands.
    table = _table(
        name,
        ["Year", "IFR 2022 forecast", "Observed", "No change (2021)"],
        [
            (
                r["year"],
                *(
                    _fmt_raw_count(float(r[c]))
                    for c in ("forecast", "actual", "last_known")
                ),
            )
            for r in rows
        ],
        (1, 2, 3),
    )

    winner_table = _table(
        "Best supported model on past series",
        ["Output", "Years ahead", "Model", "Rung"],
        [
            (
                escape(r["output"]),
                str(r["horizon"]),
                escape(r["model"]),
                str(rivals.RUNGS[r["model"]]),
            )
            for r in bt_winners
        ],
        (1, 3),
    )
    tournament_card = (
        '<div class="chart-card">'
        '<h3 class="chart-title" style="margin-top:0">Rival model tournament</h3>'
        '<p class="chart-sub">Best-supported model under the '
        f'<a href="{REPO}/blob/main/docs/decision-rule.md" target="_blank" '
        'rel="noopener noreferrer">decision rule</a> (see '
        f'<a href="{REPO}/blob/main/docs/backtest-results.md" target="_blank" '
        'rel="noopener noreferrer">full backtest results</a>). A challenger must cut '
        f"CRPS by {rivals.MIN_GAIN:.0%}, win in most domains, and cover at least "
        f"{rivals.MIN_DOMAINS} domains and {rivals.MIN_WINDOWS} non-overlapping "
        "windows. The full causal model has no historical backtest yet and cannot "
        "win here.</p>"
        f"{winner_table}"
        "</div>"
    )

    pub_table = _table(
        "Published forecasts vs. no change",
        [
            "Series",
            "Forecaster",
            "Forecasts",
            "Vintages",
            "MAPE",
            "No change",
            "Too high",
        ],
        [
            (
                escape(f"{r['domain']}: {r['series']}".replace("_", " ")),
                escape(r["forecaster"]),
                str(r["forecasts"]),
                str(r["vintages"]),
                f"{r['mape']:.0%}",
                f"{r['no_change_mape']:.0%}",
                f"{r['too_high']:.0%}",
            )
            for r in bt_published
        ],
        (2, 3, 4, 5, 6),
    )

    learn_table = _table(
        "Empirical learning rates (cost drop per doubling of output)",
        ["Series", "Years", "10%", "50%", "90%"],
        [
            (
                escape(f"{r['domain']}: {r['series']}".replace("_", " ")),
                escape(r["years"]),
                f"{r['p10']:.0%}",
                f"{r['p50']:.0%}",
                f"{r['p90']:.0%}",
            )
            for r in bt_learning
        ],
        (2, 3, 4),
    )

    covers_items = "".join(
        f"<li><strong>{escape(model)}:</strong> {escape(text)}.</li>"
        for model, text in rivals.COVERS.items()
    )

    return (
        '<div class="stat-strip">'
        '<div class="stat-pill"><span>IFR 2022 forecast MAPE</span>'
        f"<strong>{err_ifr:.1%}</strong></div>"
        '<div class="stat-pill"><span>No-change naive MAPE</span>'
        f"<strong>{err_naive:.1%}</strong></div>"
        '<div class="stat-pill"><span>Horizon checked</span>'
        f"<strong>{len(rows)} years</strong></div>"
        "</div>"
        '<div class="chart-card">'
        f'<h3 class="chart-title" style="margin-top:0">{name}</h3>'
        '<p class="chart-sub">Vertical axis starts at 400,000 robots, not zero. '
        "Weak evidence: one forecast over four years.</p>"
        f"<figure>{_legend(*((c, t) for _, c, t in series))}"
        f"{chart.svg(name, 'Observed vs IFR 2022 and no-change baseline', marks)}"
        "<figcaption>One vintage alone is weak evidence; see the multi-domain "
        "historical backtest suite and rival model tournament below.</figcaption>"
        "</figure>"
        f"<details><summary>Backtest: data table</summary>{table}</details></div>"
        f"{tournament_card}"
        '<div class="chart-card">'
        "<details><summary>Published forecasts vs. no change</summary>"
        f"{pub_table}</details>"
        "<details><summary>Empirical learning rates</summary>"
        f"{learn_table}"
        f'<p class="chart-sub">Learning rate the causal model assumes for robots: '
        f"<code>{escape(assumed_learning_rate)}</code>.</p></details>"
        "<details><summary>What the tests cover</summary>"
        f'<ul class="clean-list">{covers_items}</ul></details>'
        "</div>"
    )


def _datasets_block(root: Path) -> str:
    rows = []
    for filename, description, doc_path in DATASETS:
        path = root / "data" / filename
        count = 0
        if path.is_file():
            with path.open(encoding="utf-8", newline="") as handle:
                count = sum(1 for _ in csv.DictReader(handle))
        rows.append(
            (
                f'<a href="{REPO}/blob/main/data/{filename}" target="_blank" '
                f'rel="noopener noreferrer"><code>data/{filename}</code></a>',
                _text(description),
                str(count),
                f'<a href="{REPO}/blob/main/{doc_path}" target="_blank" '
                f'rel="noopener noreferrer">Notes</a>',
            )
        )
    return _table(
        "Validated empirical datasets in data/",
        ["File", "Contents", "Rows", "Docs"],
        rows,
        (2,),
    )


def _assumptions_block(register: dict[str, Any]) -> str:
    groups = [
        ("humanoid", "Baseline: humanoid shipments", True),
        ("industrial", "Baseline: industrial installations", True),
        ("causal", "Causal model V1 inputs", False),
        ("policy_regimes", "Policy regimes (what-if overrides)", False),
        ("fit", "History match", False),
    ]
    counts = {"measured": 0, "estimated": 0, "guess": 0}
    for g, _, _ in groups:
        for entry in register.get(g, {}).values():
            counts[entry["status"]] = counts.get(entry["status"], 0) + 1
    total = sum(counts.values()) or 1

    bar = (
        '<div class="epistemic-bar" role="img" '
        f'aria-label="Assumptions breakdown: {counts["measured"]} measured, '
        f'{counts["estimated"]} estimated, {counts["guess"]} guess">'
        '<span class="measured" '
        f'style="width:{counts["measured"] / total * 100:.1f}%"></span>'
        '<span class="estimated" '
        f'style="width:{counts["estimated"] / total * 100:.1f}%"></span>'
        '<span class="guess" '
        f'style="width:{counts["guess"] / total * 100:.1f}%"></span>'
        "</div>"
        '<div class="epistemic-summary">'
        f'<span><span class="tag measured">measured</span> {counts["measured"]}</span>'
        '<span><span class="tag estimated">estimated</span> '
        f"{counts['estimated']}</span>"
        f'<span><span class="tag guess">guess</span> {counts["guess"]}</span>'
        f"<span>Total: {total} entries in <code>assumptions.yaml</code></span>"
        "</div>"
    )

    controls = (
        '<div class="controls js-only" role="region" aria-label="Filter assumptions">'
        '<label class="control-group" for="as-group">Group '
        '<select id="as-group">'
        '<option value="all">All groups</option>'
        '<option value="humanoid">Baseline: humanoid</option>'
        '<option value="industrial">Baseline: industrial</option>'
        '<option value="causal">Causal V1</option>'
        '<option value="policy_regimes">Policy regimes</option>'
        "</select></label>"
        '<label class="control-group" for="as-status">Status '
        '<select id="as-status">'
        '<option value="all">All statuses</option>'
        '<option value="measured">Measured</option>'
        '<option value="estimated">Estimated</option>'
        '<option value="guess">Guess</option>'
        "</select></label>"
        '<input id="as-search" class="search-input" type="search" '
        'placeholder="Search input, rationale, source…" '
        'aria-label="Search assumptions">'
        f'<span id="as-count" class="count-label">{total} of {total} inputs</span>'
        "</div>"
    )

    boxes = []
    for g, title, open_by_default in groups:
        section = register.get(g, {})
        if not section:
            continue
        rows = []
        row_attrs = []
        for name, entry in section.items():
            status = entry["status"]
            val = _format_assumption_value(entry)
            why = _text(entry["rationale"])
            src = entry.get("source", "")
            if src:
                link_html = _linkify_sources(src, name)
                if link_html:
                    why += f"<br>{link_html}"
            if "last_verified" in entry:
                verified = escape(str(entry["last_verified"]))
                why += f' <span class="verified-note">verified {verified}</span>'
            search_blob = f"{g}.{name} {val} {status} {entry['rationale']} {src}"
            rows.append(
                (
                    f"<code>{escape(f'{g}.{name}')}</code>",
                    f'<span class="val-cell">{escape(val)}</span>',
                    f'<span class="tag {status}">{status}</span>',
                    f'<div class="wrap-cell">{why}</div>',
                )
            )
            row_attrs.append(
                f'data-status="{_attr(status)}" data-search="{_attr(search_blob)}"'
            )

        table = _table(
            title,
            ["Input", "Value / distribution", "Status", "Rationale & sources"],
            rows,
            row_attrs=row_attrs,
        )
        open_attr = " open" if open_by_default else ""
        boxes.append(
            f'<details class="group-box" data-as-group-box="{_attr(g)}"{open_attr}>'
            f"<summary>{escape(title)}"
            f'<span class="group-meta">{len(rows)} inputs</span></summary>'
            f"{table}</details>"
        )

    empty = (
        '<p id="as-empty" class="empty-msg hidden">'
        "No assumptions match this filter.</p>"
    )
    return bar + controls + "".join(boxes) + empty


def _nav(current: str) -> str:
    items = []
    for page in PAGES:
        here = ' aria-current="page"' if page.file == current else ""
        items.append(f'<li><a href="{page.href}"{here}>{escape(page.nav)}</a></li>')
    return f'<nav aria-label="Pages"><ul>{"".join(items)}</ul></nav>'


def _contents(page: Page) -> str:
    """Links to the sections of a page that has more than one."""
    if len(page.sections) < 2:
        return ""
    links = "".join(
        f'<li><a href="#{anchor}">{escape(label)}</a></li>'
        for anchor, label in page.sections
    )
    return f'<nav class="contents" aria-label="On this page"><ul>{links}</ul></nav>'


def _pager(index: int) -> str:
    links = []
    for step, rel, word in ((-1, "prev", "Previous"), (1, "next", "Next")):
        if 0 <= index + step < len(PAGES):
            page = PAGES[index + step]
            links.append(
                f'<a class="pager-{rel}" rel="{rel}" href="{page.href}">'
                f"<span>{word}</span>{escape(page.nav)}</a>"
            )
    return (
        f'<nav class="pager" aria-label="Previous and next page">{"".join(links)}</nav>'
    )


def _guide() -> str:
    """Cards on the home page that say what each other page holds."""
    cards = "".join(
        f'<li><a href="{page.href}"><strong>{escape(page.nav)}</strong>'
        f"<span>{escape(page.summary)}</span></a></li>"
        for page in PAGES[1:]
    )
    return (
        '<section id="guide"><h2>Explore the forecast</h2>'
        f'<ul class="guide">{cards}</ul></section>'
    )


def _old_anchors() -> str:
    """Send links into the former single page to the page that now has them."""
    moved = {anchor: page.file for page in PAGES[1:] for anchor, _ in page.sections}
    return (
        "<script>(function () {"
        f"var moved = {json.dumps(moved)};"
        "var id = location.hash.slice(1);"
        "if (Object.prototype.hasOwnProperty.call(moved, id)) "
        'location.replace(moved[id] + "#" + id);'
        "})();</script>"
    )


def _reliability_block(results: list[dict[str, Any]]) -> str:
    rows = []
    for row in results:
        lo, mid, hi = row["mtbi_2026"]
        rows.append(
            (
                _text(row["case"]),
                str(row["sites"]),
                f"{mid:.1f} h",
                f"{lo:.1f} – {hi:.1f} h",
                f"{row['effective']:,.0f}",
            )
        )
    ratio = reliability.movement(results)
    verdict = (
        "The pooled sites narrow <code>mtbi_2026</code>."
        if reliability.settled(results)
        else (
            f"The medians still move by a factor of <strong>{ratio:.1f}×</strong> "
            "across priors and site filters, so the published range for "
            "<code>mtbi_2026</code> stays wide."
        )
    )
    table = _table(
        "Pooled 2026 MTBI estimates from published site hours and interventions",
        ["Case", "Sites", "2026 median", "80% range", "Effective draws"],
        rows,
        (1, 2, 3, 4),
    )
    return (
        "<h3>Pooled reliability evidence</h3>"
        f"<p>A hierarchical pooling model combines published operating hours and "
        f"intervention counts in <code>data/interventions.csv</code> outside the "
        f"simulator. {verdict} "
        f'<a href="{REPO}/blob/main/docs/pooled-mtbi.md" target="_blank" '
        f'rel="noopener noreferrer">Full pooling notes</a>.</p>'
        f"{table}"
    )


def _sdl_block(result: sdl.SDLResult) -> str:
    summary_rows = sdl.summary(result)
    by_key = {
        (r["metric"], r["year"], r["domain"]): r
        for r in summary_rows
        if not r["sector"] and not r["bottleneck"]
    }
    domain_labels = {
        "chemistry_materials": "Chemistry & materials",
        "biology": "Biology",
    }
    metrics = [
        ("lab_mtbi", "Lab MTBI (hours)", lambda v: f"{v:.1f} h"),
        ("validated_throughput", "Validated E1 exp/week/cell", lambda v: f"{v:,.0f}"),
        ("cost_per_experiment", "Cost per E1 exp (2026 US$)", _fmt_usd),
    ]
    rows = []
    for dom in sdl.DOMAINS:
        for key, label, fmt in metrics:
            r26 = by_key[(key, 2026, dom)]
            r30 = by_key[(key, 2030, dom)]
            r35 = by_key[(key, 2035, dom)]
            rows.append(
                (
                    domain_labels.get(dom, dom),
                    label,
                    fmt(r26["p50"]),
                    f"{fmt(r30['p50'])} ({fmt(r30['p10'])}–{fmt(r30['p90'])})",
                    f"{fmt(r35['p50'])} ({fmt(r35['p10'])}–{fmt(r35['p90'])})",
                )
            )
    table = _table(
        "Self-driving laboratory (V2) medians and 80% ranges by domain",
        ["Domain", "Metric", "2026", "2030 (p10–p90)", "2035 (p10–p90)"],
        rows,
        (2, 3, 4),
    )
    return (
        f"{table}"
        f'<p>See <a href="{REPO}/blob/main/docs/self-driving-labs.md" '
        f'target="_blank" rel="noopener noreferrer">self-driving labs (V2)</a> '
        "for shifting bottlenecks, coupled hardware boosts and gate tests.</p>"
    )


def render(
    root: Path | str = ".",
    *,
    causal_samples: int | None = None,
    compare_samples: int | None = None,
    backtest_draws: int | None = None,
) -> dict[str, str]:
    """Return each page of the site, keyed by file name."""
    root = Path(root)
    register = assumptions.load(root / "assumptions.yaml")
    n_causal = causal_samples or int(register["causal_samples"])
    n_compare = compare_samples or min(4_000, n_causal)
    n_backtest = backtest_draws or rivals.DRAWS

    base_runs = baseline.run(register)
    industrial_base = _quantiles_dict(base_runs["industrial"])

    # Two threads, because numpy releases the lock for most of the work.
    with ThreadPoolExecutor(2) as pool:
        causal_result, supply_result = pool.map(
            lambda loops: causal.simulate(register, loops, n_causal),
            (causal.Loops(), causal.SUPPLY_ONLY),
        )
    supply_result = calibration.widen(supply_result)
    sdl_result = sdl.simulate(register, n=n_compare)
    rel_rows = reliability.load(root / "data")
    rel_results = reliability.fit_all(
        register, rel_rows, n=min(reliability.DRAWS, max(2_000, n_causal))
    )
    humanoid_models = {
        rivals.TREND: _quantiles_dict(base_runs["humanoid"]),
        rivals.SUPPLY: _causal_quantiles_dict(supply_result.humanoid_shipments),
        rivals.FULL: _causal_quantiles_dict(causal_result.humanoid_shipments),
    }
    chosen = decision.DEFAULT[decision.HUMANOIDS]
    humanoid = humanoid_models[chosen]
    trend = humanoid_models[rivals.TREND]
    robot_cost = {rivals.SUPPLY: supply_result, rivals.FULL: causal_result}[
        decision.DEFAULT[decision.ROBOT_COST]
    ].production_cost[:, :, 0]
    paid_sample = causal_result.paid_hours[..., : len(causal.MOBILE)].sum(axis=(2, 3))
    paid_q = _causal_quantiles_dict(paid_sample)

    sens_rows = analysis.sensitivity(register, causal_result)
    compare_rows = analysis.compare(register, n=n_compare)

    bt_series = history.load(root / "backtests")
    bt_forecasts = history.load_forecasts(bt_series, root / "backtests")
    bt_rows = rivals.backtest(register, bt_series, n=n_backtest)
    bt_winners, _ = rivals.decide(bt_rows)
    bt_published = rivals.published(bt_forecasts)
    bt_learning = rivals.learning_rates(bt_series)
    assumed_learning_rate = _format_assumption_value(
        register["causal"]["learning_rate"]
    )

    predictions = scoring.read_csv(root / "forecasts/predictions.csv")
    resolutions = scoring.read_csv(root / "forecasts/resolutions.csv")
    topics = {
        r["id"]: r["topic"] for r in scoring.read_csv(root / "forecasts/topics.csv")
    }
    observations = scoring.read_csv(root / "data/observations.csv")
    backtest = scoring.read_csv(root / "backtests/ifr_2022_forecast.csv")
    scores = scoring.score(predictions, resolutions)

    def observed(series: str) -> list[tuple[int, float]]:
        return [
            (int(r["period"]), float(r["value"]) / 1000)
            for r in observations
            if r["series"] == series
            and r["period"].isdigit()
            and r.get("region", "global") == "global"
        ]

    past_industrial = observed("industrial_installations")
    past_humanoid = observed("humanoid_shipments")
    questions = len(topics)
    resolved_count = len(scores)
    # Void questions are neither open nor scored.
    open_count = questions - len(scoring.latest_resolutions(resolutions))
    updated = max(p["date"] for p in predictions)

    if scores:
        mean_brier = sum(scores.values()) / len(scores)
        record_text = (
            f"Mean Brier score <strong>{mean_brier:.3f}</strong> across "
            f"{resolved_count} resolved question{'s' if resolved_count != 1 else ''} "
            f"({open_count} open)."
        )
        pred_card_sub = f"{resolved_count} resolved · Brier {mean_brier:.3f}"
    else:
        record_text = (
            f"0 of {questions} predictions have resolved yet, so there is no track "
            "record. The calibration chart stays hidden until at least 20 resolve."
        )
        pred_card_sub = f"{open_count} open · 0 resolved"

    summary = scenarios.summarise(causal_result, scenarios.load_records(root))
    explorer_payload = {
        "default": explorer.run(register),
        "kpis": [[key, label, unit] for key, label, unit, _ in explorer.KPIS],
        "limits": [[key, label] for key, label, _ in LIMIT_META],
        "regions": [[key, REGION_LABELS[key]] for key in causal.REGIONS],
        "types": [[key, TYPE_LABELS[key]] for key in causal.MOBILE],
        "scenarios": [s.name for s in scenarios.SCENARIOS],
        "modules": explorer.MODULES,
        "version": _version(root),
        "challenge": f"{REPO}/issues/new?template=challenge-assumption.yml",
    }
    sens_html, sens_payload = _sensitivity_block(sens_rows)
    policy_html, cases_payload = _policy_block(compare_rows, register, n_compare)

    sections = {}
    sections["forecasts"] = f"""    <section id="forecasts">
      <p class="section-kicker">01 · Headline forecasts</p>
      <h2>Humanoid and industrial robot volumes</h2>
      <p>The published median for humanoid shipments rises from
      {_num(humanoid[2026][1])} in 2026 to {_num(humanoid[2035][1])} in 2035, with an
      80% range running from {_num(humanoid[2035][0])} to {_num(humanoid[2035][2])}.
      The trend line gives {_num(trend[2035][1])} ({_num(trend[2035][0])} to
      {_num(trend[2035][2])}). On past series, ranges from both kinds of model were
      often too narrow.</p>
      {_humanoid_chart_block(humanoid_models, past_humanoid)}
      {_industrial_chart_block(industrial_base, past_industrial)}
    </section>
"""
    sections["causal"] = f"""    <section id="causal">
      <p class="section-kicker">02 · Causal model V1</p>
      <h2>Beyond shipments: capability, cost and paid work</h2>
      <p>Shipment totals mix factory work with research, entertainment, demonstrations
      and homes. The causal model tracks North Star metrics for factories and
      warehouses in China, the US and Europe (V1 scope): mean time between
      interventions (<code>MTBI</code>), cost per human-equivalent useful hour, and
      paid autonomous robot-hours.</p>
      {_causal_north_star_blocks(causal_result, robot_cost, register)}
      {_causal_diagram()}
    </section>
"""
    sections["bottlenecks"] = f"""    <section id="bottlenecks">
      <p class="section-kicker">03 · Bottlenecks, parity &amp; drivers</p>
      <h2>What holds growth back, where robots pay back first, and what matters
      most</h2>
      <p>Supply limits bind in most causal runs from 2028 onwards. Meanwhile, higher
      wages mean mobile robots reach 24-month payback years earlier in the US and
      Europe than in China—though kitting and assembly lag simpler material-handling
      tasks.</p>
      {_binding_block(causal_result)}
      {_parity_block(causal_result)}
      {sens_html}
      {_reliability_block(rel_results)}
    </section>
"""
    sections["sdl"] = f"""    <section id="sdl">
      <p class="section-kicker">04 · Self-driving labs (V2)</p>
      <h2>Closed-loop discovery in chemistry, materials and biology</h2>
      <p>The V2 submodel tracks self-driving laboratories (SDLs) separately from
      factory humanoids, modelling lab reliability (<code>MTBI</code>), validated
      experimental throughput and cost per experiment across chemistry, materials
      and biology through 2035.</p>
      {_sdl_block(sdl_result)}
    </section>
"""
    sections["policy"] = f"""    <section id="policy">
      <p class="section-kicker">06 · Model structure &amp; policy</p>
      <h2>Switching loops and trade regimes one at a time</h2>
      <p>Each case below re-runs the causal model with the exact same random draws,
      changing one feedback loop or policy regime. A change counts as
      <strong>material</strong> if its Kolmogorov–Smirnov distance from the default
      reaches {analysis.MATERIAL_DISTANCE:.2f} or more on shipments or paid hours in
      2030 or 2035.</p>
      {policy_html}
    </section>
"""
    sections["scenarios"] = f"""    <section id="scenarios">
      <p class="section-kicker">05 · Scenarios</p>
      <h2>Which future are we heading for, and how would we know?</h2>
      <p>Rules sort every causal run into one of four scenarios, so the shares add up
      to 100%. <strong>They hold only if the causal model is right</strong>, and most
      of its inputs are guesses. Each signpost can be checked by about June 2028.</p>
      {_scenarios_block(summary)}
    </section>
"""
    sections["explore"] = f"""    <section id="explore">
      <p class="section-kicker">07 · Assumption Explorer</p>
      <h2>Change an assumption and see what moves</h2>
      <p>Pick a value for any input and the project’s own Python model runs again in
      your browser, {explorer.RUNS:,} times. Inputs left alone keep their full range.
      Nothing you choose is sent anywhere.</p>
      {_explorer_block(register)}
    </section>
"""
    sections["predictions"] = f"""    <section id="predictions">
      <p class="section-kicker">08 · Track record</p>
      <h2>Publicly falsifiable predictions</h2>
      <p>{record_text} Claude, an AI model, set the first forecasts on 29 December
      2026 by judgement, with the simulations as a guide for some. Where a model can
      answer a question, its own figure is logged and scored separately. The trend line
      rests on guessed growth rates. The <a
      href="{REPO}/blob/main/forecasts/predictions.csv" target="_blank" rel="noopener
      noreferrer">prediction log</a> is strictly append-only.</p>
      {_calibration_chart(predictions, resolutions)}
      {_predictions_block(predictions, resolutions, scores, topics)}
    </section>
"""
    sections["backtest"] = f"""    <section id="backtest">
      <p class="section-kicker">09 · Backtest</p>
      <h2>How accurate were past published forecasts?</h2>
      <p>Before trusting a complex model on 2030–2035, it must beat simpler baselines
      on historical data. Below is the IFR’s 2022 industrial robot vintage, followed
      by a seven-domain historical backtest suite and rival model tournament covering
      industrial robots, solar PV, Li-ion batteries, commercial drones, DNA
      sequencing, fuel-cell cars, and solar thermal power.</p>
      {
        _backtest_block(
            backtest,
            bt_winners,
            bt_published,
            bt_learning,
            assumed_learning_rate,
        )
    }
    </section>
"""
    sections["inputs"] = f"""    <section id="inputs">
      <p class="section-kicker">10 · Assumptions &amp; empirical data</p>
      <h2>Inputs, provenance and validated datasets</h2>
      <p>Every assumption is labelled <code>measured</code>, <code>estimated</code> or
      <code>guess</code>, and validated in CI alongside {len(DATASETS)} empirical CSV
      datasets. Anyone can <a href="{REPO}/blob/main/CONTRIBUTING.md" target="_blank"
      rel="noopener noreferrer">challenge an entry</a>. The <a
      href="{REPO}/blob/main/docs/open-unknowns.md" target="_blank" rel="noopener
      noreferrer">open unknowns</a> are the guesses that matter most.</p>
      <h3>Empirical datasets</h3>
      {_datasets_block(root)}
      <h3>Assumptions register</h3>
      {_assumptions_block(register)}
    </section>
"""
    sections["method"] = f"""    <section id="method">
      <p class="section-kicker">11 · Method &amp; limits</p>
      <h2>Rival models, known faults and documentation</h2>
      <p>The project maintains a ladder of competing models: a trend-line baseline, a
      cost-and-supply-only model, the full causal V1 model with feedback loops, and
      the V2 self-driving laboratories submodel. Known limitations of the current
      causal V1 model include:</p>
      <ul class="clean-list">
        <li>2026 shipments are imposed from observation because payback alone does not
        yet explain early pilot orders.</li>
        <li>Reliability (<code>MTBI</code>) has no audited published time series, yet
        it drives both capability and supervision cost.</li>
        <li>Integration in China is assumed to cost about a third of the US figure, and
        a fixed arm a fifth less. Both are guesses.</li>
        <li>Japan and South Korea are modelled as makers and not as buyers. Their share
        of output, costs and tariffs are guesses, as are
        task-level splits.</li>
      </ul>
      <p>Full documentation: <a href="{REPO}/blob/main/docs/README.md" target="_blank"
      rel="noopener noreferrer">Vision &amp; method</a> · <a
      href="{REPO}/blob/main/docs/causal-model.md" target="_blank" rel="noopener
      noreferrer">Causal model design</a> · <a
      href="{REPO}/blob/main/docs/causal-results.md" target="_blank" rel="noopener
      noreferrer">Causal model results</a> · <a
      href="{REPO}/blob/main/docs/self-driving-labs.md" target="_blank" rel="noopener
      noreferrer">Self-driving labs (V2)</a> · <a
      href="{REPO}/blob/main/docs/empirical-data.md" target="_blank" rel="noopener
      noreferrer">Empirical data sources</a> · <a
      href="{REPO}/blob/main/docs/capability-benchmarks.md" target="_blank"
      rel="noopener noreferrer">Capability benchmarks</a> · <a
      href="{REPO}/blob/main/docs/pooled-mtbi.md" target="_blank" rel="noopener
      noreferrer">Pooled MTBI</a> · <a
      href="{REPO}/blob/main/docs/cost-time-trend.md" target="_blank" rel="noopener
      noreferrer">Cost time trend</a> · <a
      href="{REPO}/blob/main/docs/elicitation.md" target="_blank" rel="noopener
      noreferrer">Elicitation plan</a> · <a
      href="{REPO}/blob/main/docs/decision-rule.md" target="_blank" rel="noopener
      noreferrer">Decision rule</a> · <a
      href="{REPO}/blob/main/docs/decision-record.md" target="_blank" rel="noopener
      noreferrer">Decision record</a> · <a
      href="{REPO}/blob/main/docs/backtest-results.md" target="_blank" rel="noopener
      noreferrer">Backtest results</a> · <a
      href="{REPO}/blob/main/docs/open-unknowns.md" target="_blank" rel="noopener
      noreferrer">Open unknowns</a> · <a
      href="{REPO}/blob/main/docs/red-team-checklist.md" target="_blank" rel="noopener
      noreferrer">Red-team checklist</a> · <a
      href="{REPO}/blob/main/docs/release-memos.md" target="_blank" rel="noopener
      noreferrer">Release memos</a>.</p>
    </section>
"""
    hero = f"""  <div class="hero">
    <h1>How fast will advanced robots arrive?</h1>
    <p class="lede">An open forecast of humanoid and mobile manipulator deployment in
    factories and warehouses to 2035—with every assumption, bottleneck, policy regime,
    and dated prediction on show.</p>
    <aside class="notice" aria-label="Status of this work">
      <strong>Early work.</strong> Humanoid shipments come from the
      {MODEL_LABELS[chosen].lower()} model and industrial robots from the trend line,
      as set out in the <a href="{REPO}/blob/main/docs/decision-record.md"
      target="_blank" rel="noopener noreferrer">decision record</a>. The full causal
      model supplies only what no simpler model can, and it has not been tested on
      past data. Inputs to every model are mostly guesses. Do not quote these figures
      as findings.
    </aside>
    <ul class="cards">
      <li>
        <span class="card-label">Humanoids shipped in 2030</span>
        <strong class="card-value">{_num(humanoid[2030][1])}</strong>
        <span class="card-sub">80% range: {_num_short(humanoid[2030][0])} –
        {_num_short(humanoid[2030][2])}</span>
        <span class="card-alt">Trend-line median: {_num(trend[2030][1])}</span>
      </li>
      <li>
        <span class="card-label">Industrial robots in 2030</span>
        <strong class="card-value">{_num(industrial_base[2030][1])}</strong>
        <span class="card-sub">80% range: {_num_short(industrial_base[2030][0])} –
        {_num_short(industrial_base[2030][2])}</span>
        <span class="card-alt">Mature IFR baseline</span>
      </li>
      <li>
        <span class="card-label">Paid robot-hours in 2035</span>
        <strong class="card-value">{_fmt_hours_m(paid_q[2035][1])}</strong>
        <span class="card-sub">80% range: {_fmt_hours_m(paid_q[2035][0])} –
        {_fmt_hours_m(paid_q[2035][2])}</span>
        <span class="card-alt">Causal V1 · mobile, China/US/EU</span>
      </li>
      <li>
        <span class="card-label">Dated predictions</span>
        <strong class="card-value">{questions}</strong>
        <span class="card-sub">{pred_card_sub}</span>
        <span class="card-alt">Append-only public log</span>
      </li>
    </ul>
  </div>

"""
    payloads = {
        "model.html": {"sensitivity": sens_payload},
        "scenarios.html": {"cases": cases_payload},
        "explorer.html": {"explorer": explorer_payload},
    }
    version = _version(root)
    fonts_url = (
        "https://fonts.googleapis.com/css2?"
        "family=IBM+Plex+Mono:wght@400;500&"
        "family=IBM+Plex+Sans:wght@400;500;600&"
        "family=Newsreader:opsz,wght@6..72,500;6..72,600&display=swap"
    )
    favicon = (
        "data:image/svg+xml,%3Csvg%20xmlns='http://www.w3.org/2000/svg'"
        "%20viewBox='0%200%2032%2032'%3E"
        "%3Crect%20width='32'%20height='32'%20rx='6'%20fill='%230f766e'/%3E"
        "%3Cpath%20d='M7%2022l6-7%205%203%207-9'%20fill='none'%20stroke='%23fff'"
        "%20stroke-width='3'%20stroke-linecap='round'%20stroke-linejoin='round'/%3E"
        "%3C/svg%3E"
    )

    pages = {}
    for index, page in enumerate(PAGES):
        home = page.file == "index.html"
        title = (
            "Robotics Forecast — How fast will advanced robots arrive?"
            if home
            else f"{page.title} — Robotics Forecast"
        )
        intro = (
            hero
            if home
            else f'<div class="page-head"><h1>{escape(page.title)}</h1>'
            f"<p>{escape(page.summary)}</p>{_contents(page)}</div>\n"
        )
        body = "".join(sections[anchor] for anchor, _ in page.sections)
        if home:
            body += _guide()
        site_data = json.dumps(
            payloads.get(page.file, {}), separators=(",", ":")
        ).replace("</", "<\\/")
        scripts = ["site.js"]
        if page.file == "explorer.html":
            scripts.append("explorer.js")
        script_tags = "".join(
            f'<script src="{name}?v={version}"></script>' for name in scripts
        )
        redirect = _old_anchors() if home else ""
        pages[page.file] = f"""<!doctype html>
<html lang="en-GB">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>{escape(title)}</title>
<meta name="description" content="An open causal forecast of humanoid and industrial
robotics through 2035, with inputs, bottlenecks, policy regimes, backtests and a
public prediction log.">
<meta property="og:title" content="Robotics Forecast">
<meta property="og:description" content="Open baseline and causal V1 forecasts of
robotics capability, unit economics, supply bottlenecks and shipments to 2035.">
<meta property="og:type" content="website">
<meta property="og:url" content="{SITE_URL}{page.href.removeprefix("./")}">
<link rel="icon" type="image/svg+xml" href="{favicon}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="{fonts_url}" rel="stylesheet">
<link rel="stylesheet" href="site.css?v={version}">
<script>{THEME_SCRIPT}</script>{redirect}
</head>
<body>
<a class="skip" href="#main">Skip to content</a>

<header class="topbar">
  <div class="topbar-inner">
    <a class="brand" href="./">Robotics Forecast</a>
    {_nav(page.file)}
    <div class="topbar-actions">
      <button id="theme-toggle" class="theme-toggle js-only" type="button">Dark
      mode</button>
      <a class="repo-link" href="{REPO}" target="_blank" rel="noopener
      noreferrer">GitHub</a>
    </div>
  </div>
</header>

<div class="wrap">
  <main id="main">
{intro}{body}    {_pager(index)}
  </main>
</div>

<footer>
  <div class="wrap">
    <p><strong>Robotics Forecast</strong> — built automatically from
    <code>assumptions.yaml</code>, <code>data/</code>, <code>forecasts/</code>,
    <code>scenarios/</code> and <code>backtests/</code>. Everything except the
    explorer works without JavaScript.</p>
    <p class="footer-meta">Latest prediction: {escape(updated)} · Seed
    {register["seed"]} · Baseline {register["samples"]:,} runs · Causal V1
    {n_causal:,} runs · Comparisons {n_compare:,} paired runs · <a href="{REPO}"
    target="_blank" rel="noopener noreferrer">Source &amp; data (MIT)</a></p>
  </div>
</footer>

<div id="chart-tooltip" role="tooltip" aria-hidden="true"></div>
<script id="site-data" type="application/json">{site_data}</script>
{script_tags}
</body></html>
"""
    return pages


def _browser_files(root: Path) -> dict[str, bytes]:
    """The model and its inputs, as the browser will load them."""
    here = Path(__file__).parent
    files = {f"py/{m}.py": (here / f"{m}.py").read_bytes() for m in explorer.MODULES}
    files["py/assumptions.yaml"] = (root / "assumptions.yaml").read_bytes()
    for name in ("site.css", "site.js", "explorer.js", "explorer-worker.js"):
        files[name] = (here / name).read_bytes()
    return files


def _version(root: Path) -> str:
    """Changes with the files, so that a browser cannot mix old and new copies."""
    digest = hashlib.sha256()
    for name, content in sorted(_browser_files(root).items()):
        digest.update(name.encode() + b"\0" + content)
    return digest.hexdigest()[:12]


def build(
    root: Path | str = ".",
    out: Path | str = "_site",
    *,
    causal_samples: int | None = None,
    compare_samples: int | None = None,
    backtest_draws: int | None = None,
) -> Path:
    target = Path(out)
    target.mkdir(parents=True, exist_ok=True)
    pages = render(
        root,
        causal_samples=causal_samples,
        compare_samples=compare_samples,
        backtest_draws=backtest_draws,
    )
    for name, page in pages.items():
        (target / name).write_text(page, encoding="utf-8")
    for name, content in _browser_files(Path(root)).items():
        path = target / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(content)
    return target / "index.html"
