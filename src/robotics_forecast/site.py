"""Build the static site from the repository's data. No JavaScript is needed."""

import math
import re
from html import escape
from pathlib import Path

import numpy as np

from . import assumptions, baseline, scoring

REPO = "https://github.com/Joe-Heffer/robotics-forecast"
W, H, LEFT, RIGHT, TOP, BOTTOM = 720, 340, 70, 20, 16, 34


def _quantiles(paths):
    return {y: np.percentile(s, [10, 50, 90]) for y, s in paths.items()}


def _text(value: str) -> str:
    """Escape text from the data files, with typographic quotes."""
    value = re.sub(r'"([^"]*)"', "“\\1”", value).replace("'", "’")
    return escape(value)


def _num(thousands: float) -> str:
    """Format a figure held in thousands, to three significant figures."""
    value = thousands * 1000
    if value >= 1e6:
        return f"{value / 1e6:.3g} million"
    return f"{int(float(f'{value:.3g}')):,}"


def _table(caption, headers, rows, numeric=()):
    def cells(row):
        out = f'<th scope="row">{row[0]}</th>'
        for i, cell in enumerate(row[1:], 1):
            out += f"<td{' class=n' if i in numeric else ''}>{cell}</td>"
        return out

    head = "".join(f'<th scope="col">{h}</th>' for h in headers)
    body = "".join(f"<tr>{cells(r)}</tr>" for r in rows)
    return (
        f'<div class="scroll" tabindex="0" role="region" aria-label="{caption}">'
        f"<table><caption>{caption}</caption><thead><tr>{head}</tr></thead>"
        f"<tbody>{body}</tbody></table></div>"
    )


class Chart:
    """A small SVG chart with years across and thousands of robots up."""

    def __init__(self, years, ticks, log=False):
        self.years, self.ticks, self.log = years, ticks, log

    def x(self, year):
        first, last = self.years[0], self.years[-1]
        return LEFT + 12 + (year - first) / (last - first) * (W - LEFT - RIGHT - 24)

    def y(self, value):
        f = math.log if self.log else float
        low, high = f(self.ticks[0]), f(self.ticks[-1])
        return H - BOTTOM - (f(value) - low) / (high - low) * (H - TOP - BOTTOM)

    def line(self, points, css):
        path = " ".join(f"{self.x(a):.1f},{self.y(b):.1f}" for a, b in points)
        return f'<polyline class="line {css}" points="{path}"/>'

    def dots(self, points, css, label):
        return "".join(
            f'<g><circle class="hit" cx="{self.x(a):.1f}" cy="{self.y(b):.1f}" r="12"/>'
            f'<circle class="dot {css}" cx="{self.x(a):.1f}" cy="{self.y(b):.1f}" '
            f'r="4.5"/><title>{a}, {label}: {_num(b)}</title></g>'
            for a, b in points
        )

    def band(self, quantiles):
        upper = [(y, q[2]) for y, q in quantiles.items()]
        lower = [(y, q[0]) for y, q in quantiles.items()][::-1]
        path = " ".join(f"{self.x(a):.1f},{self.y(b):.1f}" for a, b in upper + lower)
        return f'<polygon class="band" points="{path}"/>'

    def svg(self, name, description, marks):
        grid = "".join(
            f'<line class="grid" x1="{LEFT}" x2="{W - RIGHT}" y1="{self.y(t):.1f}" '
            f'y2="{self.y(t):.1f}"/><text x="{LEFT - 8}" y="{self.y(t) + 4:.1f}" '
            f'text-anchor="end">{_num(t)}</text>'
            for t in self.ticks
        )
        step = 2 if len(self.years) > 11 else 1
        axis = "".join(
            f'<text x="{self.x(y):.1f}" y="{H - 10}" text-anchor="middle">{y}</text>'
            for y in self.years[::step]
        )
        return (
            f'<div class="scroll" tabindex="0" role="region" aria-label="{name} chart">'
            f'<svg viewBox="0 0 {W} {H}" role="group" aria-label="{name}. '
            f'{description}">{grid}{axis}{marks}</svg></div>'
        )


def _legend(*items):
    keys = "".join(f'<li><span class="key {c}"></span>{t}</li>' for c, t in items)
    return f'<ul class="legend">{keys}</ul>'


def _fan(name, description, chart, quantiles, observed, note):
    medians = [(y, q[1]) for y, q in quantiles.items()]
    marks = chart.band(quantiles) + chart.line(medians, "s1")
    marks += chart.dots(medians, "s1", "baseline median")
    legend = [("s1", "Baseline median"), ("range", "80% range")]
    if observed:
        if len(observed) > 1:
            marks += chart.line(observed, "s2")
        marks += chart.dots(observed, "s2", "observed")
        legend.insert(0, ("s2", "Observed"))
    rows = [(y, _num(q[0]), _num(q[1]), _num(q[2])) for y, q in quantiles.items()]
    return (
        f"<figure>{_legend(*legend)}{chart.svg(name, description, marks)}"
        f"<figcaption>{note}</figcaption></figure>"
        f"<details><summary>{name}: data table</summary>"
        + _table(
            f"{name}, baseline forecast",
            ["Year", "10th percentile", "Median", "90th percentile"],
            rows,
            (1, 2, 3),
        )
        + "</details>"
    )


def _predictions(predictions, resolutions):
    latest = {}
    for row in sorted(predictions, key=lambda r: r["date"]):
        latest[row["id"]] = row
    outcomes = scoring.latest_resolutions(resolutions)
    rows = []
    for key, row in sorted(latest.items()):
        percent = f"{float(row['probability']):.0%}"
        status = "Open"
        if key in outcomes:
            done = outcomes[key]
            word = {"1": "Yes", "0": "No", "void": "Void"}[done["outcome"]]
            status = f'<a href="{escape(done["evidence"])}">{word}</a>'
        meter = (
            f'<span class="meter" aria-hidden="true"><span style="width:{percent}">'
            f"</span></span> {percent}"
        )
        rows.append(
            (
                escape(key),
                _text(row["question"]),
                meter,
                f"<span class=nw>{row['resolves_by']}</span>",
                status,
            )
        )
    table = _table(
        "Dated predictions",
        ["ID", "Question", "Probability", "Known by", "Outcome"],
        rows,
    )
    return f'<div class="stack">{table}</div>'


def _backtest(rows):
    years = [int(r["year"]) for r in rows]
    chart = Chart(years, [400, 500, 600, 700])
    series = [
        ("actual", "s2", "Observed"),
        ("forecast", "s1", "IFR 2022 forecast"),
        ("last_known", "s3", "No change from 2021"),
    ]
    marks = ""
    for column, css, label in series:
        points = [(int(r["year"]), float(r[column]) / 1000) for r in rows]
        marks += chart.line(points, css) + chart.dots(points, css, label)
    error = scoring.mean_absolute_percentage_error
    name = "Industrial robot installations, backtest"
    table = _table(
        name,
        ["Year", "IFR forecast", "Observed", "No change"],
        [
            (
                r["year"],
                *(_num(float(r[c])) for c in ("forecast", "actual", "last_known")),
            )
            for r in rows
        ],
        (1, 2, 3),
    )
    return (
        f"<p>The IFR’s 2022 forecast was out by <strong>{error(rows, 'forecast'):.1%}"
        "</strong> on average. Assuming no change was out by "
        f"<strong>{error(rows, 'last_known'):.1%}</strong>. This is one forecast over "
        f"{len(rows)} years, so it is weak evidence.</p>"
        f"<figure>{_legend(*((c, t) for _, c, t in series))}"
        f"{chart.svg(name, 'Observed figures against two forecasts', marks)}"
        "<figcaption>The vertical axis starts at 400,000, not zero.</figcaption>"
        f"</figure><details><summary>Backtest: data table</summary>{table}</details>"
    )


def _assumptions(register):
    rows = []
    for group in assumptions.REQUIRED_GROUPS:
        section = register[group]
        for name, entry in section.items():
            if "distribution" in entry:
                spec = entry["distribution"]
                params = ", ".join(f"{k}={v}" for k, v in spec.items() if k != "type")
                value = f"{spec['type']}({params})"
            else:
                value = entry["value"]
                if isinstance(value, dict):
                    value = "; ".join(f"{k}: {v}" for k, v in value.items())
            why = _text(entry["rationale"])
            if entry.get("source"):
                why += f' <a href="{escape(entry["source"])}">Source for {name}</a>'
            status = entry["status"]
            rows.append(
                (
                    escape(f"{group}.{name}"),
                    escape(str(value)),
                    f'<span class="tag {status}">{status}</span>',
                    why,
                )
            )
    return _table("Baseline inputs", ["Input", "Value", "Status", "Reason"], rows)


def render(root: Path | str = ".") -> str:
    root = Path(root)
    register = assumptions.load(root / "assumptions.yaml")
    runs = baseline.run(register)
    humanoid = _quantiles(runs["humanoid"])
    industrial = _quantiles(runs["industrial"])
    predictions = scoring.read_csv(root / "forecasts/predictions.csv")
    resolutions = scoring.read_csv(root / "forecasts/resolutions.csv")
    observations = scoring.read_csv(root / "data/observations.csv")
    backtest = scoring.read_csv(root / "backtests/ifr_2022_forecast.csv")
    scores = scoring.score(predictions, resolutions)

    def observed(series):
        return [
            (int(r["period"]), float(r["value"]) / 1000)
            for r in observations
            if r["series"] == series
            and r["period"].isdigit()
            and r.get("region", "global") == "global"
        ]

    past_industrial = observed("industrial_installations")
    past_humanoid = observed("humanoid_shipments")
    questions = len({p["id"] for p in predictions})
    updated = max(p["date"] for p in predictions)
    record = (
        f"Mean Brier score {sum(scores.values()) / len(scores):.3f} over "
        f"{len(scores)} resolved questions."
        if scores
        else "No predictions have resolved yet, so there is no track record."
    )

    def card(label, q):
        return (
            f'<li><span class="label">{label}</span><strong>{_num(q[1])}</strong>'
            f"<span>80% range: {_num(q[0])} to {_num(q[2])}</span></li>"
        )

    humanoid_chart = Chart(
        list(range(past_humanoid[0][0], max(humanoid) + 1)),
        [10, 100, 1000, 10000],
        log=True,
    )
    industrial_chart = Chart(
        list(range(past_industrial[0][0], max(industrial) + 1)),
        [0, 250, 500, 750, 1000],
    )
    style = (Path(__file__).parent / "site.css").read_text(encoding="utf-8")

    return f"""<!doctype html>
<html lang="en-GB">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>Robotics forecast: how fast will advanced robots arrive?</title>
<meta name="description" content="An open, early-stage forecast of robot production.">
<style>{style}</style>
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header>
<h1>How fast will advanced robots arrive?</h1>
<p class="lede">An open forecast of humanoid and industrial robot numbers, with its
inputs, predictions and errors on show.</p>
<nav aria-label="Sections"><ul>
<li><a href="#humanoids">Humanoids</a></li>
<li><a href="#industrial">Industrial robots</a></li>
<li><a href="#predictions">Predictions</a></li>
<li><a href="#backtest">Backtest</a></li>
<li><a href="#inputs">Inputs</a></li>
<li><a href="#method">Method</a></li>
</ul></nav>
</header>
<main id="main">
<aside class="notice" aria-label="Status of this work">
<strong>Early work.</strong> These figures come from a simple trend-line baseline
whose growth rates are mostly guesses. The causal model is not built. Do not quote
the figures as findings.</aside>
<ul class="cards">
{card("Humanoids shipped in 2030", humanoid[2030])}
{card("Industrial robots installed in 2030", industrial[2030])}
<li><span class="label">Dated predictions</span><strong>{questions}</strong>
<span>{len(scores)} resolved</span></li>
</ul>

<section id="humanoids"><h2>Humanoid robot shipments</h2>
<p>The baseline median rises from {_num(humanoid[2026][1])} in 2026 to
{_num(humanoid[2035][1])} in 2035. By 2035 the range runs from
{_num(humanoid[2035][0])} to {_num(humanoid[2035][2])}, which is too wide to plan
around.</p>
{
        _fan(
            "Humanoid shipments a year",
            "Forecast to 2035 on a logarithmic scale",
            humanoid_chart,
            humanoid,
            past_humanoid,
            "Logarithmic scale: each gridline is ten times the one below. The observed "
            "2025 figure is approximate. The 2026 point is a projection.",
        )
    }
</section>

<section id="industrial"><h2>Industrial robot installations</h2>
<p>A mature market for comparison. The baseline median reaches
{_num(industrial[2030][1])} a year in 2030.</p>
{
        _fan(
            "Industrial installations a year",
            "Observed figures and forecast to 2030",
            industrial_chart,
            industrial,
            past_industrial,
            "Observed figures from 2016 to 2020 are rounded.",
        )
    }
</section>

<section id="predictions"><h2>Predictions</h2>
<p>{record} Claude set the first probabilities on 29 December 2026 using judgement
and the baseline. The <a href="{REPO}/blob/main/forecasts/predictions.csv">log</a>
is append-only.</p>
{_predictions(predictions, resolutions)}
</section>

<section id="backtest"><h2>How good were past forecasts?</h2>
{_backtest(backtest)}
</section>

<section id="inputs"><h2>What the baseline assumes</h2>
<p>Counts are in thousands of robots. Each input is measured (observed), estimated
(derived from data) or a guess (judgement). You can
<a href="{REPO}/issues">challenge any of them</a>.</p>
{_assumptions(register)}
</section>

<section id="method"><h2>Method and next steps</h2>
<p>The baseline extends a trend with random variation and, for humanoids, one
possible slump. It exists so that a causal model has something to beat.</p>
<p>A causal model links capability, cost per useful hour, demand, supply,
capital and policy. More robots in use would improve capability and lower cost,
which would raise demand. It is a first version, resting mostly on guesses,
and does not supply the forecasts on this page. See the
<a href="{REPO}/blob/main/docs/causal-model.md">design</a>.</p>
</section>
</main>
<footer><p>Latest prediction: {updated}. <a href="{REPO}">Source code and data</a>.
Code is MIT licensed. Figures belong to their cited sources.</p></footer>
</body>
</html>
"""


def build(root: Path | str = ".", out: Path | str = "_site") -> Path:
    target = Path(out) / "index.html"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(render(root), encoding="utf-8")
    return target
