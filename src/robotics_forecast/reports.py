"""Backtest, tournament and sensitivity reports as text, Markdown or JSON."""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np

from . import (
    analysis,
    causal,
    decision,
    fitting,
    forecast_log,
    history,
    priorities,
    reliability,
    rivals,
    scoring,
)
from .assumptions import values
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
    scored = rivals.backtest(register, series)
    rows = rivals.summary(scored)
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
    report.table(
        "calibration",
        "Range that held 80% of past volume forecasts, cost and supply model",
        rivals.calibration(scored),
        {
            "Years": _of("horizon"),
            "Domains": _of("domains"),
            "Model's own range held": _of("own", _percent),
            "Needed on each side": _of("needed", lambda x: f"×/÷ {np.exp(x):.1f}"),
            "Held, set by other domains": _of("left_out", _percent),
        },
    )
    surges = rivals.after_surges(series)
    low, mid, high = analysis.quantiles(np.array([r["ratio"] for r in surges]))
    report.data["after_surges"] = surges
    report.note(
        f"After a year in which volume grew at least {rivals.SURGE:g}-fold, log growth "
        f"the next year was {low:.0%}, {mid:.0%} and {high:.0%} of the surge (10%, 50% "
        f"and 90% points of {len(surges)} cases, many from the same series)."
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
        "tie."
    )
    report.table(
        "decision",
        "Model that supplies the published forecasts (docs/decision-record.md)",
        [
            {
                **vars(c),
                "follows_rule": c.follows_rule,
                "why": decision.REASONS[c.output],
            }
            for c in decision.record()
        ],
        {
            "Output": _of("output"),
            "Years ahead": _of("horizon"),
            "Rule picks": lambda r: r["rule"] or "-",
            "Default": _of("model"),
            "Why": _of("why"),
        },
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


def _figure(value: float) -> str:
    if not np.isfinite(value):
        return "never"
    size = abs(value)
    digits = 0 if size >= 100 else 1 if size >= 10 else 2 if size >= 0.1 else 3
    return f"{value:,.{digits}f}"


def _range(row_or_values) -> str:
    return ", ".join(_figure(x) for x in row_or_values)


SHIPMENT_YEARS = [f"shipments_{year}" for year in analysis.KEY_YEARS]


def fit(
    register: dict[str, Any],
    samples: int | None,
    cutoff: date | None = None,
    fmt: str = "text",
) -> str:
    cutoff = cutoff or register["fit_cutoff"]
    fitting.check_cutoff(register, cutoff)
    with ThreadPoolExecutor(2) as pool:
        prior, published = pool.map(
            lambda loops: causal.simulate(register, loops, samples),
            (causal.Loops(), causal.SUPPLY_ONLY),
        )
    after = fitting.fit(register, prior, cutoff)
    runs = len(after.index)
    report = Report("History match of the causal model", fmt)
    report.data["cutoff"] = cutoff.isoformat()
    report.data["runs"] = runs
    report.data["effective_runs"] = after.effective_runs
    report.note(
        f"Evidence public by {cutoff}. {after.effective_runs:,.0f} effective runs of "
        f"{runs:,} remain. Ranges are the 10%, 50% and 90% points."
    )
    if after.skipped:
        report.note("Left out by the cutoff: " + "; ".join(after.skipped) + ".")
    report.table(
        "prior_check",
        "Prior check: runs rejected as absurd",
        after.rejected,
        {"Rule": _of("rule"), "Runs": _of("share", lambda x: f"{x:.2%}")},
    )
    kept = fitting.weights(np.ones(runs, bool), [])
    found = [
        {
            "target": t.name,
            "kind": t.kind,
            "observed": t.observed,
            "implied": analysis.quantiles(t.implied).tolist(),
            "after": analysis.quantiles(t.implied[after.index]).tolist(),
            "over": float((t.z > 0).mean()),
            "alone": fitting.effective(fitting.weights(kept > 0, [t])) / runs,
        }
        for t in after.targets
    ]
    report.table(
        "targets",
        "Targets",
        found,
        {
            "Target": _of("target"),
            "Observed": lambda r: (
                ("at most " if r["kind"] == "at most" else "") + _figure(r["observed"])
            ),
            "Model before": _of("implied", _range),
            "Model after": _of("after", _range),
            "Runs above": _of("over", _percent),
            "Effective runs, this target alone": _of("alone", _percent),
        },
    )
    old, new = analysis.outcomes(prior), analysis.outcomes(after.result)
    report.table(
        "results",
        "Results before and after",
        [
            {
                "result": name,
                "before": analysis.quantiles(old[name]).tolist(),
                "after": analysis.quantiles(new[name]).tolist(),
                "distance": analysis.distance(old[name], new[name]),
            }
            for name in old
        ],
        {
            "Result": _of("result"),
            "Before": _of("before", _range),
            "After": _of("after", _range),
            "Distance": _of("distance", _two),
        },
    )

    def case(label, weight, result=prior):
        index = fitting.resample(weight, register["seed"])
        found = analysis.outcomes(result)
        return {
            "case": label,
            "effective": fitting.effective(weight) / len(weight),
            **{
                k: analysis.quantiles(found[k][index]).tolist()
                for k in (*SHIPMENT_YEARS, "mtbi_2035", "paid_hours_2035")
            },
        }

    kept, _ = fitting.prior_check(prior, values(register, "fit")["prior_limits"])
    guesses = np.where(
        kept,
        after.weight * np.exp(-0.5 * fitting.capability_what_if(register, prior)),
        0,
    )
    matched = fitting.fit(register, published, cutoff)
    equal = np.ones(runs) / runs
    cases = [
        case("Full causal, before", equal),
        case("Full causal, after", after.weight),
        case("After, errors halved", fitting.weights(kept, after.targets, 0.5)),
        case("After, errors doubled", fitting.weights(kept, after.targets, 2.0)),
        case("After, plus our own past MTBI guesses", guesses / guesses.sum()),
        case("Cost and supply, before", equal, published),
        case("Cost and supply, after", matched.weight, published),
    ]
    report.table(
        "cases",
        "How far the results depend on the choices made in matching",
        cases,
        {
            "Case": _of("case"),
            "Effective runs": _of("effective", _percent),
            **{f"Shipments {k[-4:]}": _of(k, _range) for k in SHIPMENT_YEARS},
            "MTBI 2035": _of("mtbi_2035", _range),
            "Paid hours 2035": _of("paid_hours_2035", _range),
        },
    )
    informed = sum(r["informed"] for r in after.inputs)
    report.table(
        "inputs",
        f"Inputs: {informed} informed by history, {len(after.inputs) - informed} left "
        "as judgement",
        after.inputs,
        {
            "Input": _of("input"),
            "Status": _of("status"),
            "Before": _of("before", _range),
            "After": _of("after", _range),
            "Width kept": _of("width", _percent),
            "Distance": _of("distance", _two),
            "History": lambda r: "informs" if r["informed"] else "silent",
        },
    )
    report.note(
        "History informs an input if the match moves it by a Kolmogorov-Smirnov "
        f"distance of {analysis.MATERIAL_DISTANCE:g} or more."
    )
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


def _mean(values: list[float]) -> float:
    return sum(values) / len(values)


def _with_interval(values: list[float], groups: list[str]) -> str:
    span = scoring.interval(values, groups)
    text = f"{_mean(values):.3f}"
    if span is None:
        return f"{text} (no interval: fewer than {scoring.MIN_GROUPS} groups)"
    return f"{text} (90% interval {span[0]:.3f} to {span[1]:.3f})"


def _versus(pairs: list[tuple[float, float, str]]) -> str:
    """Mean score of ours and theirs on the same questions, and the difference."""
    ours, theirs = [a for a, _, _ in pairs], [b for _, b, _ in pairs]
    gap = _with_interval([a - b for a, b, _ in pairs], [group for _, _, group in pairs])
    return f"judged {_mean(ours):.3f}, theirs {_mean(theirs):.3f}, difference {gap}"


def score(log: forecast_log.Log) -> str:
    """Scores for every resolved question. Lower is better throughout."""
    records = scoring.collect(
        log["predictions.csv"], log["resolutions.csv"], log["questions.csv"]
    )
    judged = {s.question: s for s in records if s.model is None}
    if not judged:
        return "No predictions have resolved yet."
    ours = list(judged.values())
    groups = [s.group for s in ours]
    count = f"{len(ours)} questions in {len(set(groups))} independent groups"
    out = [f"Judged forecasts: {count}. Lower scores are better.", ""]
    out.append(
        f"{'id':<6}{'forecast':>9}{'answer':>8}{'Brier':>8}{'log':>8}{'daily':>8}"
    )
    for s in ours:
        out.append(
            f"{s.question:<6}{s.probability:>9.0%}{'yes' if s.outcome else 'no':>8}"
            f"{s.brier:>8.3f}{s.log:>8.3f}{s.time_weighted:>8.3f}"
        )
    out += [
        "",
        f"Mean Brier score: {_with_interval([s.brier for s in ours], groups)}",
        f"Mean log score: {_with_interval([s.log for s in ours], groups)}",
        "Mean daily Brier score: "
        + _with_interval([s.time_weighted for s in ours], groups),
    ]

    pairs = [(s.probability, s.outcome) for s in ours]
    out += ["", "Calibration"]
    if len(pairs) < scoring.MIN_CALIBRATION:
        out.append(f"Shown once {scoring.MIN_CALIBRATION} questions have resolved.")
    else:
        parts = scoring.decompose(pairs)
        out.append(
            "Brier score {score:.3f} = reliability {reliability:.3f} - resolution "
            "{resolution:.3f} + uncertainty {uncertainty:.3f} + spread within "
            "buckets {within:+.3f}".format(**parts)
        )
        out.append(f"{'mean forecast':>14}{'happened':>10}{'n':>5}")
        for p, o, n in scoring.calibration(pairs):
            out.append(f"{p:>14.0%}{o:>10.0%}{n:>5}")

    first: dict[str, dict] = {}
    for row in sorted(log["predictions.csv"], key=lambda r: r["date"]):
        first.setdefault(row["id"], row)
    topics = {row["id"]: row["topic"] for row in log["topics.csv"]}
    splits: dict[str, list[scoring.Scored]] = {}
    for s in ours:
        for name in (
            f"{forecast_log.horizon(first[s.question])} term",
            forecast_log.TOPICS[topics[s.question]],
        ):
            splits.setdefault(name, []).append(s)
    large = {k: v for k, v in splits.items() if len(v) >= scoring.MIN_BREAKDOWN}
    out += ["", f"Subsets with {scoring.MIN_BREAKDOWN} or more questions"]
    for name, rows in large.items():
        text = _with_interval([s.brier for s in rows], [s.group for s in rows])
        out.append(f"{name}: {text} (n={len(rows)})")
    if not large:
        out.append("None.")

    # Each comparison uses the judged forecast in force on the day of the other
    # one, so that neither side gains from later news.
    out += ["", "Against each model, on the same questions (Brier score)"]
    matched: dict[str, list[tuple[float, float, str]]] = {}
    for s in records:
        if s.model is None:
            continue
        mine = judged[s.question].on(s.history[-1][0])
        if mine is not None:
            matched.setdefault(s.model, []).append(
                (scoring.brier(mine, s.outcome), s.brier, s.group)
            )
    for model, rows in matched.items():
        out.append(f"{model} (n={len(rows)}): {_versus(rows)}")
    if not matched:
        out.append("None resolved.")

    out += ["", "Against outside forecasts, on the same questions"]
    latest_benchmarks: dict[tuple[str, str], dict[str, str]] = {}
    for row in sorted(log["benchmarks.csv"], key=lambda r: r["recorded_on"]):
        s = judged.get(row["id"])
        day = date.fromisoformat(row["recorded_on"])
        if s and day < s.known:
            latest_benchmarks[(row["id"], row["forecaster"])] = row
    outside: dict[str, list[tuple[float, float, str]]] = {}
    points = []
    for row in latest_benchmarks.values():
        s = judged[row["id"]]
        mine = s.on(date.fromisoformat(row["recorded_on"]))
        if mine is None:
            continue
        if row["kind"] == "probability":
            theirs = scoring.brier(float(row["value"]), s.outcome)
            outside.setdefault(row["forecaster"], []).append(
                (scoring.brier(mine, s.outcome), theirs, s.group)
            )
        else:
            side = (
                "on the line"
                if mine == 0.5
                else "right side"
                if (mine > 0.5) == bool(s.outcome)
                else "wrong side"
            )
            points.append(
                f"{row['forecaster']} on {row['id']}: "
                f"{'right' if int(row['implies']) == s.outcome else 'wrong'} side of "
                f"the line; judged {mine:.0%}, {side}"
            )
    for name, rows in outside.items():
        out.append(f"{name} (n={len(rows)}): {_versus(rows)}")
    # A point forecast carries no probability, so it cannot have a Brier score.
    out += points
    if not outside and not points:
        out.append("None resolved.")
    return "\n".join(out)


def pool_mtbi(register: dict[str, Any], folder: Path | str, fmt: str) -> str:
    """Estimate `mtbi_2026` from published interventions, under several priors."""
    rows = reliability.load(folder)
    results = reliability.fit_all(register, rows)
    report = Report("Pooled estimate of MTBI", fmt)
    report.table(
        "sites",
        "Sites with both hours and interventions",
        rows,
        {
            "System": _of("system"),
            "Site": _of("site"),
            "Period": _of("period"),
            "Hours": _of("hours", _figure),
            "Interventions": _of("interventions", _figure),
            "Counted by": _of("measured_by"),
            "Use": _of("use"),
        },
    )
    report.table(
        "fits",
        "Ranges (10%, 50%, 90%) before and after",
        results,
        {
            "Case": _of("case"),
            "Sites": _of("sites"),
            "MTBI 2026, prior": _of("mtbi_2026_before", _range),
            "MTBI 2026, fitted": _of("mtbi_2026", _range),
            "Yearly growth, prior": _of("growth_before", _range),
            "Yearly growth, fitted": _of("growth", _range),
        },
    )
    ratio = reliability.movement(results)
    verdict = (
        "The data settle the level well enough to replace the current range."
        if reliability.settled(results)
        else "The data do not settle the level, so the current range stays."
    )
    report.note(
        f"The median for 2026 moves by a factor of {ratio:.1f} between the cases that "
        f"the rule compares. The rule allows {reliability.SETTLED:g}. {verdict}"
    )
    report.data["settled"] = reliability.settled(results)
    return report.text()
