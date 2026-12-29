"""Backtest, tournament and sensitivity reports as text, Markdown or JSON."""

import json
from pathlib import Path
from typing import Any

from . import analysis, causal, history, priorities, rivals
from .scenarios import SCENARIOS

FORMATS = ("text", "markdown", "json")
Row = dict[str, Any]


class Report:
    """Collects tables and notes, and prints them in one format."""

    def __init__(self, title: str, fmt: str):
        self.fmt = fmt
        self.parts = [f"# {title}" if fmt == "markdown" else title]
        self.data: dict[str, Any] = {}

    def note(self, text: str) -> None:
        self.parts.append(text)

    def bullets(self, items) -> None:
        self.parts.append("\n".join(f"* {item}" for item in items))

    def table(self, key, title, rows, columns, raw=None) -> None:
        """`columns` maps a heading to a function that turns a row into a cell."""
        self.data[key] = rows if raw is None else raw
        cells = [list(columns)]
        cells += [[str(show(row)) for show in columns.values()] for row in rows]
        if self.fmt == "markdown":
            lines = ["| " + " | ".join(line) + " |" for line in cells]
            lines.insert(1, "|" + "---|" * len(columns))
            title = f"## {title}"
        else:
            widths = [max(map(len, column)) for column in zip(*cells, strict=True)]
            lines = [
                "  ".join(
                    cell.ljust(width) if i == 0 else cell.rjust(width)
                    for i, (cell, width) in enumerate(zip(line, widths, strict=True))
                )
                for line in cells
            ]
        gap = "\n\n" if self.fmt == "markdown" else "\n"
        self.parts.append(title + gap + "\n".join(lines))

    def text(self) -> str:
        if self.fmt == "json":
            return json.dumps(self.data, indent=1)
        return "\n\n".join(self.parts)


def _percent(value: float | None) -> str:
    return "-" if value is None else f"{value:.0%}"


def _of(key, show=str):
    return lambda row: show(row[key])


def _two(value: float) -> str:
    return f"{value:.2f}"


def _name(row: Row) -> str:
    return f"{row['domain']}: {row['series']}".replace("_", " ")


def _whole(value: float) -> str:
    return f"{value:,.0f}"


def backtest(register: dict[str, Any], folder: Path | str, fmt: str = "text") -> str:
    series = history.load(folder)
    forecasts = history.load_forecasts(series, folder)
    rows = rivals.summary(rivals.backtest(register, series))
    report = Report("Backtests of the rival models", fmt)
    report.note(
        "CRPS and pinball loss are on the logarithm of the outcome. Lower is better. "
        "Skill is the cut in CRPS against the trend line. Coverage should be near 80%. "
        "Windows counts cutoffs whose forecasts do not overlap, which is nearer to the "
        "number of independent tests. Revised counts cutoffs that use figures "
        "published later than the cutoff allows, so hindsight may have leaked in."
    )
    report.table(
        "scores",
        "Scores by series and years ahead",
        rows,
        {
            "Series": _name,
            "Years": _of("horizon"),
            "Model": _of("model"),
            "Cutoffs": _of("cutoffs"),
            "Windows": _of("windows"),
            "Revised": _of("revised"),
            "CRPS": _of("crps", _two),
            "Skill": _of("skill", _percent),
            "Pinball 10/50/90": lambda r: "/".join(
                _two(r[f"pinball_{q}"]) for q in (10, 50, 90)
            ),
            "Coverage": _of("covered", _percent),
            "MAPE": _of("ape", _percent),
        },
    )
    report.table(
        "published",
        "Published forecasts against no change",
        rivals.published(forecasts),
        {
            "Series": _name,
            "Forecaster": _of("forecaster"),
            "Forecasts": _of("forecasts"),
            "Vintages": _of("vintages"),
            "Windows": _of("windows"),
            "MAPE": _of("mape", _percent),
            "No change": _of("no_change_mape", _percent),
            "Too high": _of("too_high", _percent),
        },
    )
    spec = analysis.values(register, "causal")["learning_rate"]
    report.table(
        "learning_rates",
        "Fall in cost for each doubling of output",
        rivals.learning_rates(series),
        {
            "Series": _name,
            "Years": _of("years"),
            "10%": _of("p10", _percent),
            "50%": _of("p50", _percent),
            "90%": _of("p90", _percent),
        },
    )
    report.note(f"The causal model assumes, for robots: {spec}.")
    _coverage(report)
    return report.text()


def _coverage(report: Report) -> None:
    report.data["covers"] = rivals.COVERS
    report.note(
        "## What the tests cover"
        if report.fmt == "markdown"
        else "What the tests cover"
    )
    report.bullets(f"{model}: {text}." for model, text in rivals.COVERS.items())


def tournament(
    register: dict[str, Any], folder: Path | str, samples: int, fmt: str = "text"
) -> str:
    rows = rivals.backtest(register, history.load(folder))
    winners, contests = rivals.decide(rows)
    forward, causes = rivals.forward(register, samples)
    report = Report("Rival model tournament", fmt)
    report.note(
        "The rule is in docs/decision-rule.md. A challenger must cut CRPS by "
        f"{rivals.MIN_GAIN:.0%}, win in most domains, and be tested on "
        f"{rivals.MIN_DOMAINS} domains and {rivals.MIN_WINDOWS} separate windows. "
        "Otherwise the simpler model stays."
    )
    report.table(
        "winners",
        "Best supported model on past series",
        winners,
        {
            "Output": _of("output"),
            "Years ahead": _of("horizon"),
            "Model": _of("model"),
            "Rung": lambda r: rivals.RUNGS[r["model"]],
        },
    )
    report.table(
        "contests",
        "Every comparison",
        contests,
        {
            "Output": _of("output"),
            "Years": _of("horizon"),
            "Challenger": _of("challenger"),
            "Incumbent": _of("incumbent"),
            "CRPS cut": _of("gain", _percent),
            "Domains won": lambda r: f"{r['domains_won']} of {r['domains']}",
            "Windows": _of("windows"),
            "Passes": lambda r: "yes" if r["passes"] else "no",
        },
    )
    robots = [
        r
        for r in rivals.summary(rows)
        if r["domain"] == "industrial_robots" and r["model"] in rivals.LADDER
    ]
    report.table(
        "robots",
        "Industrial robots alone, the only robot series with a past to test",
        robots,
        {
            "Years ahead": _of("horizon"),
            "Model": _of("model"),
            "Windows": _of("windows"),
            "Skill over trend line": _of("skill", _percent),
            "Beats trend line": lambda r: (
                "-"
                if r["model"] == rivals.TREND or r["skill"] is None
                else "yes"
                if r["skill"] >= rivals.MIN_GAIN
                else "no"
            ),
        },
    )
    report.note(
        "The full causal model has no backtest on any output or horizon, so it cannot "
        "win here. It copies industrial installations from the trend line, which is a "
        "tie. The trend line keeps supplying the published forecasts until issue 32 "
        "is settled."
    )
    shown = [r for r in forward if r["year"] in analysis.KEY_YEARS]
    report.table(
        "forward",
        "Forward runs, thousands a year",
        shown,
        {
            "Series": _of("series"),
            "Model": lambda r: r["model"] + (" (copied)" if r["copied"] else ""),
            "Year": _of("year"),
            "10%": _of("p10", _whole),
            "50%": _of("p50", _whole),
            "90%": _of("p90", _whole),
            "Distance from trend": _of("distance", _two),
        },
        raw=forward,
    )
    report.note(
        "Distance is the Kolmogorov-Smirnov distance: 0 for the same distribution, 1 "
        "for no overlap. Forward runs show where models disagree. They say nothing "
        "about which is right."
    )
    report.table(
        "causes",
        "Why the models diverge: median humanoid shipments before and after a change",
        causes,
        {"Change": _of("change")}
        | {
            f"{year}": lambda r, year=year: (
                f"{r[f'before_{year}']:,.0f} to {r[f'after_{year}']:,.0f} "
                f"({r[f'distance_{year}']:.2f})"
            )
            for year in analysis.KEY_YEARS
        },
    )
    _coverage(report)
    return report.text()


def _share(signs: dict[str, Row], measure: str, year: int):
    """A cell with a variance share, marked if the input lowers the outcome."""

    def show(row: Row) -> str:
        if row[measure] < 0.005:
            return "-"
        lowers = signs[row["input"]][f"{measure}_{year}"] < 0
        return f"{row[measure]:.0%}" + (" (-)" if lowers else "")

    return show


def sensitivity(
    register: dict[str, Any],
    samples: int | None,
    top: int,
    fmt: str = "text",
    by: str = "mean",
    fixed: bool = False,
) -> str:
    rows = analysis.sensitivity(register, causal.simulate(register, n=samples))
    report = Report("Which uncertain inputs matter most", fmt)
    report.note(
        "Causal model. Each figure is the share of an outcome's variance that would go "
        "if the input were known, measured on ranks. (-) marks inputs that lower the "
        "outcome. Rankings depend on the range given to each guess: too narrow a range "
        "makes an input look unimportant."
    )
    signs = {row["input"]: row for row in rows}
    for year in analysis.KEY_YEARS:
        leaders = []
        for rank, row in enumerate(analysis.leading(rows, year, top, by), start=1):
            lead = priorities.lead(row["input"])
            leaders.append(
                {
                    "rank": rank,
                    **row,
                    "issue": lead.issue,
                    "url": f"{priorities.REPOSITORY}{lead.issue}",
                    "feasibility": lead.feasibility,
                    "evidence": lead.evidence,
                }
            )

        def issue(row):
            number = f"#{row['issue']}"
            return f"[{number}]({row['url']})" if fmt == "markdown" else number

        report.table(
            f"top_{year}",
            f"Top {len(leaders)} guesses and estimates, {year}",
            leaders,
            {
                "Input": lambda r: f"{r['rank']}. {r['input']}",
                "Status": _of("status"),
                "Mean": _of("mean", _percent),
                "Shipments": _share(signs, "shipments", year),
                "Paid hours": _share(signs, "paid_hours", year),
                "US cost": _share(signs, "us_cost", year),
                "MTBI": _share(signs, "mtbi", year),
                "Task": issue,
                "Feasibility": _of("feasibility"),
                "Evidence": _of("evidence"),
            },
        )
        left = analysis.unexplained(rows, year)
        report.data[f"unexplained_{year}"] = left
        report.note(
            "Left over (inputs acting together): "
            + ", ".join(f"{k.replace('_', ' ')} {v:.0%}" for k, v in left.items())
            + "."
        )
    trend = [
        {"year": year, **row}
        for year in analysis.KEY_YEARS
        for row in analysis.trend_variance(register, year)
    ]
    report.table(
        "trend_line",
        "Trend line: share of the variance of log humanoid shipments",
        trend,
        {
            "Input": _of("input"),
            "Year": _of("year"),
            "Status": _of("status"),
            "Share": _of("share", _percent),
        },
    )
    report.note(
        "The trend line's median growth rates are single guesses with no range of "
        "their own. persistent_log_sd stands for the error in them."
    )
    if fixed:
        report.table(
            "fixed",
            "Fixed inputs: change in the 2035 median from 10% below to 10% above",
            analysis.fixed_inputs(register)[:top],
            {
                "Input": _of("input"),
                "Status": _of("status"),
                "Shipments": _of("shipments_2035", _percent),
                "Paid hours": _of("paid_hours_2035", _percent),
                "US cost": _of("us_cost_2035", _percent),
                "MTBI": _of("mtbi_2035", _percent),
            },
        )
        report.note(
            "These inputs have one value and no range, so the tables above cannot "
            "show them. Shares are capped at 100%."
        )
    return report.text()


def scenarios(summary: Row, fmt: str = "text") -> str:
    report = Report("Scenarios from the causal model", fmt)
    report.note(
        "Rules place each run in one scenario. Probabilities hold only if the causal "
        "model is right. Now takes account of signposts with evidence."
    )
    rows = [
        {"scenario": s.name, "start": start, "now": now, "rule": s.rule}
        for s, start, now in zip(
            SCENARIOS, summary["prior"], summary["current"], strict=True
        )
    ]
    report.table(
        "scenarios",
        "Probabilities",
        rows,
        {
            "Scenario": _of("scenario"),
            "Start": _of("start", _percent),
            "Now": _of("now", _percent),
        },
    )
    report.bullets(f"{s.name}: {s.rule}" for s in SCENARIOS)
    posts = [
        {
            "id": post["id"],
            "event": post["signpost"].event,
            "chance": post["chance"],
            "answer": answer,
            "probabilities": post[answer],
            "evidence": summary["records"].get(post["id"]),
        }
        for post in summary["signposts"]
        for answer in ("yes", "no")
        if post[answer]
    ]
    columns: dict[str, Any] = {
        "Signpost": _of("event", lambda x: x.replace("`", "")),
        "Chance": _of("chance", _percent),
        "Answer": _of("answer"),
    }
    for i, s in enumerate(SCENARIOS):
        columns[s.name] = lambda row, i=i: _percent(row["probabilities"][i])
    report.table("signposts", "If a signpost is settled", posts, columns)
    return report.text()
